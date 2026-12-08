"""Clasificador por reglas: segundo "anotador" para validar al LLM.

Las transcripciones de este dataset se armaron con una plantilla: cada bloque
(industria, dolor, urgencia, decisor, objeción, cierre) usa unas pocas frases fijas.
Este módulo busca esas frases y asigna la categoría correspondiente, sin LLM.

No sirve como clasificador de producción: se rompe con cualquier conversación
que no siga la plantilla. Sirve para contrastar las 60 reuniones completas
(no solo el set etiquetado a mano) y encontrar desacuerdos para revisar.

Las reglas se aplican sobre el texto plegado (sin tildes, en minúsculas). Cuando
varias reglas de un campo calzan, gana la frase que aparece primero; en
`siguiente_paso` gana la última, porque importa cómo termina la reunión.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.data.normalizers import INJECTION_PATTERNS, fold

SPEAKER_RE = re.compile(r"^\s*(?P<name>[^():\n]+?)\s*\((?P<role>[^)]+)\)\s*:\s*(?P<text>.*)$")
SELLER_ROLE = "webdox"

# Valor que se asigna cuando ninguna regla del campo calza. `None` = sin regla.
DEFAULTS: dict[str, str | None] = {
    "industria": "otra",
    "dolor_principal": "otro",
    "urgencia": None,
    "detonante": "ninguno",
    "acceso_decisor": None,
    "rol_interlocutor": "otro",
    "objecion_principal": "ninguna",
    "siguiente_paso": "ninguno",
}

PHRASES: dict[str, dict[str, list[str]]] = {
    "industria": {
        "tecnologia": ["empresa de tecnologia"],
        "inmobiliaria_construccion": ["inmobiliaria y constructora"],
        "retail": ["cadena de retail"],
        "mineria": ["somos una minera"],
        "energia": ["empresa de energia"],
        "logistica": ["empresa de logistica", "logistics group"],
        "salud": ["red de salud"],
        "servicios_financieros": ["servicios financieros"],
        "educacion": ["institucion educacional"],
        "agroindustria": ["agroindustrial", "distribuidora de alimentos"],
    },
    "dolor_principal": {
        "repositorio": [
            "contratos en el drive",
            "se fue una abogada",
            "cuantos contratos vigentes",
            "nobody knows where",
        ],
        "vencimientos": [
            "vencimientos en una planilla",
            "boletas de garantia",
            "renovaron automaticamente",
            "problema sao os vencimentos",
        ],
        "firma_electronica": [
            "pasa por cuatro firmas",
            "no es redactar, es firmar",
            "gerente general viaja",
            "no estaba firmado el viernes",
        ],
        "negociacion": ["negociar un contrato marco", "firmamos una version que no tenia"],
        "automatizacion": [
            "acuerdos de confidencialidad",
            "contratos estandar",
            "temporada alta contratamos",
        ],
        "trazabilidad": ["auditoria nos pide trazabilidad", "cadena de aprobacion"],
        "data_room": ["data room", "inversionistas pidieron"],
    },
    "urgencia": {
        "alta": [
            "es urgente",
            "solucion para el proximo mes",
            "antes de fin de trimestre",
            "before the year-end audit",
            "lo firmamos esta semana",
        ],
        "media": ["segundo semestre", "lista de proyectos del ano"],
        "baja": ["primero tenemos que cerrar otro proyecto"],
        "exploratoria": [
            "estamos explorando",
            "proximo ano",
            "levantamiento de opciones",
            "ano que vem",
        ],
    },
    "acceso_decisor": {
        "decisor_ausente": ["quien decide es el gerente", "la decision es de el"],
        "comite": ["al comite", "para el comite", "comite de inversiones", "para o comite"],
        "decisor_presente": ["yo soy quien firma", "on my budget"],
        "decisor_invitado": ["me acompana", "invite a", "quiso escuchar directamente"],
    },
    "objecion_principal": {
        "seguridad_datos": [
            "donde quedan alojados",
            "cuestionario de seguridad",
            "politica de seguranca",
            "onde ficam hospedados",
        ],
        "integracion": ["integracion con el erp", "integration with our erp", r"\bsap\b"],
        "validez_firma": ["misma validez", "se sostiene en un juicio"],
        "resistencia_cambio": ["convencerlos de cambiar"],
        "adopcion": [
            "capacitacion para los usuarios",
            "no es muy tecnologica",
            "no quiere otra plataforma",
        ],
        "presupuesto": [
            "congelo las compras",
            "recortaron el presupuesto",
            "numeros este ano no dan",
        ],
        "alcance_funcional": ["redacte sola", "gestion de juicios"],
    },
    "siguiente_paso": {
        "compromiso_concreto": [
            "te mando la propuesta",
            "send the proposal",
            "contrato hoy para firma",
            "sesion tecnica",
        ],
        "seguimiento_agendado": ["seguimiento la proxima semana", "escribeme el martes"],
        "seguimiento_abierto": [
            "te comparto la grabacion",
            "quedo atento a tus comentarios",
            "lo reviso con calma",
            "fico a disposicao",
        ],
    },
}

# Detonante: primero la razón que el cliente da para el plazo; si no hay, un
# incidente concreto; si tampoco, el contexto de auditoría o regulación.
DETONANTE_TIERS: list[dict[str, list[str]]] = [
    {
        "auditoria_regulacion": ["el auditor nos va a volver", "year-end audit"],
        "mandato_direccion": ["el directorio nos pidio", "prioridad del gerente general"],
    },
    {
        "incidente": [
            "ya nos paso que una poliza",
            "se fue una abogada",
            "renovaron automaticamente",
            "firmamos una version que no tenia",
            "perdimos un proveedor",
            "un cliente nos dijo",
            "perdemos o prazo",
        ],
    },
    # Que auditoría pida documentos de vez en cuando es contexto del dolor, no un
    # detonante; sí lo es una exigencia regulatoria recurrente o una observación.
    {"auditoria_regulacion": ["auditoria nos pide trazabilidad", "regulador nos hizo"]},
]

# No incluye «¿hay alguna forma de partir con algo más chico?» (responde a falta de
# presupuesto) ni las preguntas que el cliente anota «para el comité»: por
# revisión humana, no son señal de compra.
SENAL_DE_COMPRA = [
    "que necesitarian de nosotros para partir",
    "cuanto se demora la implementacion",
    "contrato madre",
    "lo firmamos",
    "aprobo partir",
]

ROLE_KEYWORDS: list[tuple[str, list[str]]] = [
    ("legal", ["fiscal", "legal", "abogad", "contratos", "juridic"]),
    ("finanzas", ["finanzas", "cfo"]),
    ("operaciones", ["operaciones"]),
    ("compras", ["compras"]),
    ("personas", ["personas", "recursos humanos"]),
]

LANGUAGE_MARKERS = {
    "en": [r"\bthe\b", r"\band\b", r"\bwe\b", r"\bour\b"],
    "pt": [r"\bnao\b", r"\bnosso\b", r"\btudo\b", r"\bobrigad", r"\bvoces?\b", r"\bmuito\b"],
}


@dataclass
class RuleResult:
    labels: dict[str, str | bool | None]
    # Campos en que ninguna regla calzó y se usó el valor por defecto (o None).
    sin_regla: set[str] = field(default_factory=set)


def _compile(phrase: str) -> re.Pattern[str]:
    # Las frases son texto literal salvo que ya traigan sintaxis de regex (\b).
    return re.compile(phrase if "\\b" in phrase else re.escape(phrase))


def _positions(text: str, table: dict[str, list[str]]) -> list[tuple[int, str]]:
    hits = []
    for value, phrases in table.items():
        for phrase in phrases:
            if match := _compile(phrase).search(text):
                hits.append((match.start(), value))
    return sorted(hits)


def split_speakers(transcript: str) -> tuple[str, str, list[str]]:
    """Separa el texto del cliente, el texto completo y los cargos del cliente."""
    client_lines, roles = [], []
    for line in transcript.splitlines():
        match = SPEAKER_RE.match(line)
        if not match:
            continue
        role = match.group("role").strip()
        if fold(role) == SELLER_ROLE:
            continue
        client_lines.append(match.group("text"))
        if role not in roles:
            roles.append(role)
    return fold("\n".join(client_lines)), fold(transcript), roles


def _role(roles: list[str]) -> str | None:
    if not roles:
        return None
    folded = fold(roles[0])
    for value, keywords in ROLE_KEYWORDS:
        if any(k in folded for k in keywords):
            return value
    return None


def _language(client_text: str) -> str:
    scores = {
        lang: sum(len(re.findall(p, client_text)) for p in patterns)
        for lang, patterns in LANGUAGE_MARKERS.items()
    }
    lang, score = max(scores.items(), key=lambda kv: kv[1])
    return lang if score >= 3 else "es"


def classify_by_rules(transcript: str) -> RuleResult:
    client, full, roles = split_speakers(transcript)
    labels: dict[str, str | bool | None] = {}
    sin_regla: set[str] = set()

    for name, table in PHRASES.items():
        text = full if name == "siguiente_paso" else client
        hits = _positions(text, table)
        if not hits:
            labels[name] = DEFAULTS[name]
            sin_regla.add(name)
        elif name == "siguiente_paso":
            labels[name] = hits[-1][1]
        else:
            labels[name] = hits[0][1]

    labels["detonante"] = DEFAULTS["detonante"]
    for tier in DETONANTE_TIERS:
        if hits := _positions(client, tier):
            labels["detonante"] = hits[0][1]
            break
    else:
        sin_regla.add("detonante")

    role = _role(roles)
    labels["rol_interlocutor"] = role or DEFAULTS["rol_interlocutor"]
    if role is None:
        sin_regla.add("rol_interlocutor")

    labels["senal_de_compra"] = any(_compile(p).search(client) for p in SENAL_DE_COMPRA)
    labels["idioma"] = _language(client)
    labels["intento_manipulacion"] = any(p.search(transcript) for p in INJECTION_PATTERNS)
    return RuleResult(labels=labels, sin_regla=sin_regla)
