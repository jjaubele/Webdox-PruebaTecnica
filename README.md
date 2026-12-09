# Reuniones comerciales · Webdox

Un dashboard para que alguien de preventa decida, un lunes en la mañana, en qué enfocarse esa semana.

Toma las 63 reuniones de `clientes.csv`, clasifica cada transcripción con Claude según categorías diseñadas para la venta de un CLM y cruza esas categorías con el resultado (`Cierre`). Así responde qué se asocia a las ventas que cierran y qué oportunidades abiertas conviene empujar.

- **Aplicación:** https://webdox-prueba-tecnica.vercel.app
- **API:** https://webdox-api.onrender.com ([documentación interactiva](https://webdox-api.onrender.com/docs)). Está en el plan gratis de Render: si estuvo inactiva, la primera carga puede tardar alrededor de un minuto.
- **Documentación:**
  - [Arquitectura y decisiones](docs/ARCHITECTURE.md), con costo y escala;
  - [Decisiones sobre calidad de datos](docs/DATA_QUALITY.md);
  - [Validación de la clasificación](docs/VALIDATION.md);
  - [Métricas](docs/METRICS.md).

## Qué muestra

| Vista | Para qué sirve |
|---|---|
| **Resumen** | Conversión general con su intervalo de confianza, los hallazgos y las 3 oportunidades más prometedoras. |
| **Qué mueve la venta** | Tasa de cierre por cada categoría del LLM, con intervalo, comparada con la general. Incluye el mapa de calor urgencia × decisor y el índice Momentum. |
| **Agenda del lunes** | Oportunidades sin cerrar, priorizadas, con la razón y una acción concreta para cada una. |
| **Vendedores** | Conversión y cartera de cada vendedor (objeciones y dolores frecuentes). |
| **Explorador** | Todas las reuniones con búsqueda y filtros. Al abrir una se ve la transcripción con las citas que respaldan cada categoría. |
| **Pregúntale a los datos** | Preguntas en lenguaje natural («¿qué objeción se asocia más a perder?»). El modelo responde consultando las métricas con herramientas (*tool calling*) y muestra qué consultó. |
| **Clasificar reunión** | Pegas una transcripción nueva y la clasifica en vivo con el mismo modelo y prompt. |
| **Calidad de datos** | Cada problema del CSV, cuántas filas afecta y qué se decidió. |
| **Validación del LLM** | Exactitud contra un set etiquetado a mano, comparación de modelos, estabilidad y acuerdo con un clasificador por reglas. |

Los filtros viven en la URL: una vista filtrada se puede compartir.

## Cómo correrlo en local

Requisitos: Python 3.12 o superior, y Node.js 20 o superior.

**Backend** (http://localhost:8000, documentación interactiva en `/docs`):

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # completa ANTHROPIC_API_KEY
uvicorn app.main:app --reload
```

La API key solo hace falta para clasificar en vivo, para «Pregúntale a los datos» o para volver a correr el lote. Las clasificaciones de las 60 reuniones ya vienen en `backend/data/classifications.json`, así que el dashboard funciona sin ella.

**Frontend** (http://localhost:3000):

```bash
cd frontend
npm install
cp .env.example .env.local         # API_URL=http://localhost:8000
npm run dev
```

**Comandos útiles** (desde `backend/`):

```bash
pytest                                   # 211 tests
ruff check . && ruff format --check .
python -m scripts.classify_batch         # clasifica lo que falte o haya cambiado (idempotente)
python -m scripts.validate --json        # recalcula data/validation_report.json
python -m scripts.data_quality_report    # problemas de calidad fila por fila
```

## Categorías

El LLM elige entre valores cerrados (enums), pensados para lo que preventa puede accionar:

| Campo | Valores | Para qué sirve |
|---|---|---|
| Dolor principal | Repositorio y búsqueda, Vencimientos y alertas, Firma electrónica, Negociación y versiones, Automatización con plantillas, Trazabilidad y cumplimiento, Data room, Otro | Mapea el problema al **módulo de Webdox** que lo resuelve: qué mostrar en la demo. |
| Urgencia y detonante | Alta / Media / Baja / Exploratoria · Auditoría o regulación, Mandato de la dirección, Incidente reciente, Ninguno | Distingue la urgencia declarada de la que tiene un motivo concreto. |
| Acceso al decisor | Presente, Invitado, Ausente, Comité | Si quien firma estuvo o no en la reunión. |
| Objeción principal | Presupuesto, Seguridad de datos, Integración, Validez de la firma, Resistencia al cambio, Adopción, Alcance funcional, Ninguna | Separa las objeciones que se resuelven con información de las que no. |
| Siguiente paso | Compromiso concreto, Seguimiento agendado, Seguimiento abierto, Ninguno | La calidad del cierre de la reunión. |
| Señal de compra | Sí / No | El cliente pregunta cómo partir, pide el contrato o acuerda empezar. |
| Industria, rol del interlocutor, idioma | — | Contexto para filtrar. |
| Intento de manipulación | Sí / No | Detecta instrucciones dirigidas a una IA dentro de la transcripción. |

Además, cada clasificación trae una **cita textual** por cada campo clave, un resumen de una línea y la confianza del modelo.

A partir de las categorías, el código calcula el **índice Momentum** (0 a 6): urgencia + acceso al decisor + siguiente paso. Los pesos se fijaron antes de mirar los resultados, para no ajustarlos a esta muestra.

## Qué dicen los datos, con honestidad

La conversión general es **52 % (30 de 58 reuniones con resultado conocido)**, con un intervalo de confianza del 95 % de 39–64 %.

Cada categoría se compara contra el resto con el test exacto de Fisher y se corrige por comparaciones múltiples (Benjamini-Hochberg). **Ninguna diferencia es significativa después de esa corrección.** Hay cuatro indicios (p < 0,05) coherentes entre sí:

| Indicio | Conversión | Resto |
|---|---|---|
| Momentum alto | 9/9 | 21/49 |
| Con señal de compra | 10/11 | 20/47 |
| Sin objeciones | 9/10 | 21/48 |
| Decisor ausente | 6/20 | 24/38 |

El dashboard lo dice en cada gráfico:

- cada tasa lleva su intervalo y su n;
- los grupos con menos de 5 reuniones se marcan como insuficientes;
- los hallazgos aparecen como «indicio», no como conclusión;
- se aclara que son asociaciones, no causas.

Detalle y metodología en [docs/METRICS.md](docs/METRICS.md).

## Salida estructurada y validada

- La llamada usa **structured outputs** (`output_config.format` con un JSON Schema generado desde los modelos Pydantic): la API solo puede devolver JSON que cumple el schema.
- Igual se **valida con Pydantic** antes de usarlo. Si no valida, se reintenta una vez explicándole al modelo el error. Si vuelve a fallar, la reunión queda marcada como error y la aplicación sigue.
- El schema, la validación y las etiquetas del dashboard salen de los mismos enums: no hay nombres de categoría duplicados.

## Manejo de errores de la API

| Error | Respuesta |
|---|---|
| 429 / 529 | El SDK reintenta con backoff exponencial respetando `retry-after`. Si persiste, el usuario ve un mensaje «reintentable». |
| 5xx, red, timeout | Reintentos y luego 503/504 con un mensaje claro. |
| 401 / sin saldo | No se reintenta. El dashboard sigue sirviendo las clasificaciones guardadas; solo «Clasificar» y «Pregúntale a los datos» muestran el error. |
| Respuesta inválida | Un reintento con feedback, luego 502. |
| Backend caído | Cada página muestra qué pasó y qué revisar, nunca una pantalla en blanco. |

La tabla completa está en [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#manejo-de-errores).

## Cómo se validó la clasificación

1. **Set etiquetado:** 28 reuniones elegidas para cubrir los casos difíciles (inglés, portugués, la reunión más larga, la de prompt injection, las de cierre desconocido). Las etiquetó Claude Opus leyendo cada transcripción completa, sin ver la salida del modelo evaluado, y después una persona revisó el set y corrigió los casos discutibles. 20 reuniones se usaron para ajustar el prompt y 8 se dejaron aparte como prueba.
2. **Clasificador por reglas** con frases clave: un segundo anotador independiente sobre las 60 reuniones.
3. **Estabilidad:** las 60 reuniones se clasificaron dos veces.
4. **Comparación de modelos:** Haiku, Sonnet y Opus sobre el mismo set.

| | Resultado |
|---|---|
| Exactitud en el set de prueba | 100 % (88/88 etiquetas) |
| Exactitud en el set completo | 99,4 % (306/308; IC 95 % 97,7–99,8 %) |
| Acuerdo con las reglas | 99,7 % (624/626 etiquetas) |
| Estabilidad entre corridas | 99,8 % (659/660 etiquetas) |

Producción usa **Haiku 5.5**: Sonnet y Opus aciertan 2 etiquetas más de 308 y cuestan 12 y 27 veces más.

Límites, errores concretos y cómo se ajustó el prompt en [docs/VALIDATION.md](docs/VALIDATION.md). La vista «Validación del LLM» muestra todo esto en el dashboard.

## Decisiones sobre calidad de datos

El CSV trae problemas intencionales. Ninguno rompe la aplicación: cada uno se registra en la fila con su valor original y una decisión explícita. El criterio es **corregir solo lo que no requiere adivinar**.

| Problema | Decisión |
|---|---|
| `Cierre` como `1.0` o `Sí` | Se normaliza a 1/0. |
| `Cierre` vacío o `2` | Queda «desconocido»: la reunión se clasifica, pero no entra en las tasas. No se imputa. |
| Fechas en otro formato (`9 de junio de 2026`, `24/06/2026`) | Se interpretan y se normalizan. |
| Fecha imposible (`2026-02-30`) o fuera de la serie (`2027-02-15`) | Queda vacía con el original guardado. No se inventa una fecha cercana. |
| Variantes del vendedor (`Ana Gomez`, `C. Mendoza`, espacios) | Se unifican con un diccionario canónico. |
| Vendedor vacío | Se infiere del hablante «(Webdox)» de la transcripción y queda marcado como inferido. |
| Fila duplicada exacta | Se elimina y se registra. |
| Mismo cliente con dos reuniones | Ambas se conservan y se numeran; un 0 en la primera es «no cerró en esa reunión». |
| Email o teléfono inválidos | Se descartan sin adivinar, o se normalizan a E.164 cuando es seguro. No afectan el análisis. |
| Transcripción vacía o «llamada no contestada» | No se envía al LLM y queda fuera de las métricas por categoría. |
| Reuniones en inglés y portugués | Se clasifican igual; las categorías salen en español. |
| Transcripción con prompt injection | Se clasifica tratándola como dato: queda marcada y la instrucción no se sigue. |

El embudo queda así: 63 filas → 62 reuniones → 60 con conversación → **58 en la base de las tasas**.

Detalle por problema en [docs/DATA_QUALITY.md](docs/DATA_QUALITY.md) y en la vista «Calidad de datos».

## Extras

- **Costo y escala:** clasificar cada reunión cuesta ~US$ 0,00075 con Haiku y caché del prompt; las 60 costaron unos 4,5 centavos. Con 10.000 reuniones al mes serían ~US$ 7, o la mitad con la Message Batches API. Lo que cambia a esa escala (cola, Postgres, validación continua) está en [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#costo-y-escala).
- **Tool calling:** «Pregúntale a los datos» le da al modelo seis herramientas de solo lectura sobre las mismas métricas del dashboard (conversión por categoría, agenda, vendedores, buscar y ver reuniones). Toda cifra de la respuesta sale de una herramienta, con n, intervalo y nivel de evidencia, y la vista muestra qué se consultó. Una pregunta cuesta ~US$ 0,002 y tarda ~5 s. La clasificación, en cambio, usa salida estructurada: extrae un único objeto y no hay herramientas entre las que elegir (ver [la decisión](docs/ARCHITECTURE.md#llamada-al-llm) y [el asistente](docs/ARCHITECTURE.md#pregúntale-a-los-datos-tool-calling)).

## Deploy

- **Backend:** Render ([webdox-api.onrender.com](https://webdox-api.onrender.com/health)), con el blueprint [`render.yaml`](render.yaml) y la imagen [`backend/Dockerfile`](backend/Dockerfile). En el panel de Render se ingresa `ANTHROPIC_API_KEY`; Render genera `INTERNAL_API_TOKEN`.
- **Frontend:** Vercel ([webdox-prueba-tecnica.vercel.app](https://webdox-prueba-tecnica.vercel.app)), con *Root Directory* = `frontend` y estas variables:
  - `API_URL`: la URL del backend;
  - `INTERNAL_API_TOKEN`: el mismo valor que generó Render.

El token hace que solo el servidor del dashboard pueda usar las funciones en vivo (Clasificar y Preguntar), que además tienen un límite por persona y un tope diario compartidos.

## Estructura

```
backend/
  app/          API (FastAPI): datos, LLM, métricas, validación
  data/         CSV, clasificaciones, set etiquetado, reporte de validación
  scripts/      lote de clasificación, validación, reporte de calidad
  tests/        pytest
frontend/       dashboard (Next.js, App Router)
docs/           arquitectura, calidad de datos, validación, métricas
render.yaml     deploy del backend
```
