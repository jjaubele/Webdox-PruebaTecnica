"""Catálogo de problemas de calidad de datos y de la decisión que se toma con cada uno.

Es la única fuente de verdad: lo usan la limpieza, la API (vista «Calidad de datos»)
y la documentación (`docs/DATA_QUALITY.md`).
"""

from __future__ import annotations

from dataclasses import dataclass

from app.data.models import DataIssue, IssueCode, Severity


@dataclass(frozen=True)
class IssueSpec:
    severity: Severity
    title: str
    decision: str


CATALOG: dict[IssueCode, IssueSpec] = {
    IssueCode.CLIENTE_FALTANTE: IssueSpec(
        Severity.WARNING,
        "Nombre de cliente vacío",
        "Se muestra como «(sin nombre)». La reunión se analiza igual.",
    ),
    IssueCode.CLIENTE_ESPACIOS: IssueSpec(
        Severity.INFO,
        "Espacios sobrantes en el nombre del cliente",
        "Se recortan y colapsan los espacios. Sin pérdida de información.",
    ),
    IssueCode.CLIENTE_MULTIPLES_REUNIONES: IssueSpec(
        Severity.INFO,
        "Cliente con más de una reunión",
        "No es un error: cada reunión se conserva como una fila propia y se numera "
        "(1.ª, 2.ª…). El cierre se interpreta por reunión, así que un 0 en la primera "
        "significa «no cerró en esa reunión», no «se perdió el cliente».",
    ),
    IssueCode.EMAIL_FALTANTE: IssueSpec(
        Severity.WARNING,
        "Email vacío",
        "Queda vacío. El email no se usa en el análisis, solo como dato de contacto.",
    ),
    IssueCode.EMAIL_INVALIDO: IssueSpec(
        Severity.WARNING,
        "Email con formato inválido",
        "Se descarta (no se adivina la corrección) y se conserva el valor original "
        "en el reporte. No afecta el análisis.",
    ),
    IssueCode.TELEFONO_FALTANTE: IssueSpec(
        Severity.WARNING,
        "Teléfono vacío",
        "Queda vacío. No afecta el análisis.",
    ),
    IssueCode.TELEFONO_INVALIDO: IssueSpec(
        Severity.WARNING,
        "Teléfono con caracteres o largo inválidos",
        "Se descarta (no se adivinan dígitos). No afecta el análisis.",
    ),
    IssueCode.TELEFONO_REFORMATEADO: IssueSpec(
        Severity.INFO,
        "Teléfono con formato no estándar",
        "Se normaliza a E.164 (+ y solo dígitos), quitando espacios o agregando el «+» "
        "cuando faltaba.",
    ),
    IssueCode.VENDEDOR_VARIANTE: IssueSpec(
        Severity.INFO,
        "Variante del nombre de un vendedor",
        "Se unifica con el nombre canónico (sin distinguir tildes, mayúsculas, espacios "
        "ni iniciales). Sin esto, las métricas por vendedor quedarían partidas.",
    ),
    IssueCode.VENDEDOR_FALTANTE: IssueSpec(
        Severity.WARNING,
        "Vendedor vacío y no inferible",
        "Se agrupa como «Sin asignar» en las métricas por vendedor.",
    ),
    IssueCode.VENDEDOR_INFERIDO: IssueSpec(
        Severity.WARNING,
        "Vendedor vacío, inferido desde la transcripción",
        "Se toma el hablante «Nombre (Webdox)» y se asigna solo si su nombre calza con "
        "exactamente un vendedor conocido. Queda marcado como inferido.",
    ),
    IssueCode.FECHA_FALTANTE: IssueSpec(
        Severity.ERROR,
        "Fecha vacía",
        "Queda sin fecha y fuera de los gráficos temporales.",
    ),
    IssueCode.FECHA_FORMATO_ALTERNATIVO: IssueSpec(
        Severity.INFO,
        "Fecha en un formato distinto de AAAA-MM-DD",
        "Se interpreta (DD/MM/AAAA o «9 de junio de 2026») y se normaliza a ISO.",
    ),
    IssueCode.FECHA_INVALIDA: IssueSpec(
        Severity.ERROR,
        "Fecha imposible o ilegible",
        "Queda vacía (por ejemplo, 30 de febrero). No se inventa una fecha cercana. "
        "La reunión sigue en el resto de las métricas.",
    ),
    IssueCode.FECHA_SOSPECHOSA: IssueSpec(
        Severity.ERROR,
        "Fecha futura o muy lejos del resto de la serie",
        "Probable error de tipeo, pero no hay certeza de cuál era la fecha real: queda "
        "vacía para no deformar la serie temporal. El valor original se conserva.",
    ),
    IssueCode.CIERRE_REFORMATEADO: IssueSpec(
        Severity.INFO,
        "Cierre escrito de otra forma (1.0, Sí, No…)",
        "Se interpreta sin ambigüedad como 1 o 0.",
    ),
    IssueCode.CIERRE_FALTANTE: IssueSpec(
        Severity.ERROR,
        "Cierre vacío",
        "Queda como «desconocido»: la reunión se clasifica y aparece en el dashboard, "
        "pero no entra en el cálculo de conversión.",
    ),
    IssueCode.CIERRE_INVALIDO: IssueSpec(
        Severity.ERROR,
        "Cierre con un valor fuera del dominio 0/1",
        "Queda como «desconocido» (por ejemplo, «2»). No se fuerza a 0 ni a 1 ni se "
        "deduce desde la transcripción: el LLM nunca ve ni predice el resultado.",
    ),
    IssueCode.TRANSCRIPCION_VACIA: IssueSpec(
        Severity.ERROR,
        "Transcripción vacía",
        "No hubo reunión que analizar: no se envía al LLM y queda fuera de las métricas "
        "por categoría. Sí aparece en el explorador.",
    ),
    IssueCode.TRANSCRIPCION_SIN_DIALOGO: IssueSpec(
        Severity.ERROR,
        "Transcripción sin diálogo (por ejemplo, «llamada no contestada»)",
        "Igual que la vacía: no se envía al LLM y queda fuera de las métricas por categoría.",
    ),
    IssueCode.TRANSCRIPCION_EXTENSA: IssueSpec(
        Severity.INFO,
        "Transcripción mucho más larga que el resto",
        "Se procesa completa (cabe en el contexto del modelo). Queda marcada porque "
        "cuesta más tokens.",
    ),
    IssueCode.POSIBLE_PROMPT_INJECTION: IssueSpec(
        Severity.WARNING,
        "La transcripción contiene instrucciones dirigidas a una IA",
        "Se clasifica igual, pero el prompt trata la transcripción como dato y nunca como "
        "instrucción, y el resultado lleva la marca `intento_manipulacion`. Esta "
        "detección por patrones es una segunda capa de defensa.",
    ),
    IssueCode.DUPLICADO_ELIMINADO: IssueSpec(
        Severity.INFO,
        "Fila duplicada",
        "Se conserva la primera aparición y se eliminan las copias idénticas (mismo "
        "cliente, fecha, contacto y transcripción), para no contar dos veces la misma venta.",
    ),
}


def make_issue(
    code: IssueCode, field: str, raw_value: str | None = None, detail: str | None = None
) -> DataIssue:
    spec = CATALOG[code]
    return DataIssue(
        code=code,
        field=field,
        severity=spec.severity,
        raw_value=raw_value,
        detail=detail or spec.title,
    )
