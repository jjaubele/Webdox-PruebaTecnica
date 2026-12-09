# Arquitectura y decisiones

## Vista general

```mermaid
flowchart LR
    U[Navegador] -->|HTML con datos| N[Next.js<br/>Server Components<br/>y Server Action]
    N -->|GET /api/*| A[FastAPI]
    N -->|POST /api/classify y /api/ask<br/>con token interno| A
    A --> R[Repository<br/>limpieza + métricas en memoria]
    R --> CSV[(clientes.csv)]
    R --> J[(classifications.json)]
    A -->|clasificación y preguntas en vivo| C[API de Anthropic<br/>Claude Haiku 5.5]
    B[scripts/classify_batch.py] -->|lote, con caché| C
    B --> J
    V[scripts/validate.py] --> G[(gold_labels.json)]
    V --> VR[(validation_report.json)]
    R --> VR
```

Son dos procesos:

- **Backend (FastAPI, Python):** limpia el CSV, guarda y valida las clasificaciones, calcula las métricas y expone la API.
- **Frontend (Next.js):** renderiza el dashboard en el servidor.

El navegador nunca habla directo con el backend ni con el LLM.

## La clasificación es un lote, no una consulta por visita

Las 60 reuniones con conversación se clasifican una vez con `scripts/classify_batch.py`. El resultado queda en `data/classifications.json`, que está versionado en el repositorio.

**Por qué:**

- **Reproducible:** las métricas, la validación y el dashboard leen exactamente las mismas etiquetas.
- **Gratis por visita:** abrir el dashboard no gasta créditos ni depende de que la API de Anthropic esté disponible.
- **Revisable:** el set etiquetado a mano se compara contra un archivo fijo, y un cambio de prompt deja un diff visible.

El lote es **idempotente**. Cada registro guarda una `cache_key`, un hash de la transcripción, la versión del prompt, el schema, el modelo y el esfuerzo. Volver a correr el lote solo procesa lo nuevo, lo que cambió o lo que falló. Cada resultado se escribe apenas llega, así que un corte no pierde trabajo.

El LLM se llama en vivo solo desde «Clasificar reunión» (`POST /api/classify`) y «Pregúntale a los datos» (`POST /api/ask`), con límites de uso (ver más abajo).

## Backend

```
backend/app/
  data/         lectura del CSV, normalizadores, limpieza y catálogo de problemas de calidad
  llm/          schema (enums cerrados), prompt versionado, cliente de Anthropic, lote, caché, precios
  assistant/    «Pregúntale a los datos»: herramientas sobre las métricas y loop de tool calling
  analytics/    Wilson, Fisher, Benjamini-Hochberg, métricas por categoría, Momentum, agenda
  validation/   set etiquetado a mano, clasificador por reglas, acuerdo entre fuentes
  services/     Repository: arma las vistas (reunión + clasificación) y las recarga si cambian los archivos
  api/          rutas, filtros comunes, esquemas de respuesta, rate limit
  core/         configuración por variables de entorno
```

### Decisiones principales

- **Una sola fuente de verdad por concepto:**
  - Los enums de `llm/schema.py` generan el JSON Schema que recibe el modelo, la validación con Pydantic y las etiquetas que muestra el dashboard (`GET /api/categories`). El frontend no duplica ningún nombre de categoría.
  - El catálogo de problemas de calidad (`data/quality.py`) alimenta la limpieza, la API y la vista de calidad.
- **El LLM nunca ve el `Cierre`.** La variable que se analiza no se contamina, y una transcripción tampoco puede manipular el resultado (ver la fila 27).
- **Estadística hecha a mano y probada:** Wilson, Fisher exacto y Benjamini-Hochberg están en `analytics/stats.py`, sin scipy, para mantener liviana la imagen. Los tests los comparan con valores de referencia de scipy y R.
- **Filtros como un modelo Pydantic** (`api/filters.py`) con `extra="forbid"`. Los mismos filtros sirven para el listado, las métricas y la agenda, y un parámetro desconocido devuelve un 422 claro en vez de ignorarse.
- **Todos los errores tienen el mismo formato:** `{error, mensaje, reintentable}`. El frontend muestra `mensaje` tal cual, en español.

## Llamada al LLM

Por cada reunión se hace una llamada a la Messages API:

- **System prompt fijo y versionado** (`PROMPT_VERSION = "v3"`) marcado con `cache_control`. En el lote, 56 de 60 llamadas leyeron el prompt desde la caché. Las 4 restantes fueron las primeras, que corren en paralelo.
- **Transcripción entre delimitadores**, con la instrucción explícita de tratarla como dato y nunca como orden.
- **Salida estructurada** con `output_config.format` y un JSON Schema generado desde Pydantic: la API solo puede devolver JSON que cumpla el schema.
- **Validación con Pydantic de todos modos.** Si falla, por ejemplo porque la respuesta se cortó, se reintenta una vez explicándole al modelo qué estuvo mal.

Se usó salida estructurada en vez de *tool calling* forzado porque la tarea es extraer un único objeto, no elegir entre herramientas. El resultado es el mismo contrato (un JSON validado) con menos maquinaria. *Tool calling* sí se usa donde el modelo tiene que decidir qué consultar: en [«Pregúntale a los datos»](#pregúntale-a-los-datos-tool-calling).

### Manejo de errores

| Situación | Qué hace el backend | Qué ve el usuario |
|---|---|---|
| 429 o 529 (límite de uso o API saturada) | El SDK reintenta con backoff exponencial y respeta `retry-after` (4 reintentos) | Si persiste: 503 «reintentable», con `Retry-After: 30` |
| 5xx, error de red | Igual que el anterior | 503 reintentable |
| Timeout (90 s) | Igual que el anterior | 504 reintentable |
| 401, 403, sin saldo, modelo inválido | No reintenta: fallaría igual. En el lote, detiene el proceso | 503 con un mensaje claro; el dashboard sigue funcionando con el caché |
| JSON que no valida | Un reintento con el error de validación como feedback | 502 reintentable si vuelve a fallar |
| El modelo se niega a responder | Error `refusal` | 422 no reintentable |
| Backend caído o lento | — | Cada página muestra un aviso con qué revisar, nunca una pantalla en blanco |

En el lote, un error en una reunión no detiene el resto. Esa reunión queda marcada y se reintenta en la próxima corrida.

### Protección de los endpoints en vivo

`POST /api/classify` y `POST /api/ask` gastan créditos, así que comparten cuatro barreras. Se revisan en este orden: token, tamaño y por último los límites, para que un texto inválido no consuma cupo.

1. **Tamaño:** máximo 20.000 caracteres por transcripción y 500 por pregunta (413). Un texto sin diálogo o una pregunta vacía se rechazan antes de llamar al modelo (422).
2. **Por persona:** 5 llamadas por minuto por IP, sumando ambos endpoints (429).
3. **Global:** 300 llamadas por día entre ambos (429 no reintentable). Acota el gasto de la demo a menos de US$ 1 al día.
4. **Token interno:** en producción, el endpoint exige la cabecera `X-Internal-Token`, que solo conoce el servidor de Next.js. Sin esto, cualquiera podría llamar al backend directo y falsear `X-Forwarded-For` para saltarse el límite por IP.

## Pregúntale a los datos (tool calling)

El usuario pregunta en lenguaje natural y Claude decide qué consultar. El backend le ofrece seis herramientas de solo lectura (`assistant/tools.py`), que reutilizan el mismo código que el dashboard (`compute_metrics`, `build_agenda`, los filtros):

| Herramienta | Qué devuelve |
|---|---|
| `metricas_generales` | Conversión con IC 95 %, cobertura y hallazgos |
| `conversion_por_campo` | Tasa por cada valor de un campo, con n, IC, lift, p, q y nivel de evidencia |
| `buscar_reuniones` | Reuniones filtradas, con su clasificación y resumen |
| `ver_reunion` | Categorías, citas y problemas de datos de una reunión (sin la transcripción) |
| `agenda` | Oportunidades abiertas priorizadas con acciones |
| `vendedores` | Conversión y cartera por vendedor |

**El loop** (`assistant/agent.py`) es manual, no el Tool Runner (en beta), porque hacía falta controlar tres cosas:

- **Un tope de 6 rondas** de herramientas, para acotar costo y latencia. Si se alcanza, el usuario recibe un error claro.
- **Registrar cada llamada** (herramienta, entrada, si falló y un resumen del resultado) para mostrarla bajo la respuesta: el usuario puede auditar de dónde sale cada número.
- **El mismo mapeo de errores** de la API que la clasificación (`LLMError`).

**Decisiones:**

- **Entradas validadas con Pydantic** (`extra="forbid"`, enums cerrados, límites de `limite`). Una entrada inválida no rompe el loop: vuelve al modelo como `tool_result` con `is_error`, y el modelo corrige. Por ejemplo, un vendedor mal escrito devuelve la lista de nombres válidos, en vez de cero resultados en silencio.
- **Los schemas de las herramientas salen de los mismos modelos Pydantic y enums** que la clasificación: no hay nombres de categoría duplicados.
- **No se fuerza `tool_choice`.** El system prompt exige que toda cifra salga de una herramienta y define la honestidad estadística: dar cerradas/n e intervalo, usar el nivel de evidencia («indicio» no es «demostrado») y no hablar de causas.
- **`ver_reunion` no devuelve la transcripción:** basta con las citas, la respuesta es más barata y una transcripción con *prompt injection* (fila 27) no llega entera al modelo. Aun así, el prompt trata todo lo que devuelven las herramientas como datos.
- **System prompt y herramientas van en caché** (son fijos): cada ronda solo paga la conversación nueva.
- **Historial corto:** se envían las últimas 6 preguntas y respuestas como texto, sin los resultados de las herramientas. Una repregunta vuelve a consultar los datos en vez de confiar en cifras viejas.

**Medido:** una pregunta típica usa 1 o 2 herramientas y 2 llamadas al modelo, tarda ~5 s y cuesta ~US$ 0,002 con Haiku 5.5. Los tests usan un cliente falso que simula rondas de `tool_use`, errores de herramienta, llamadas en paralelo, el tope de pasos y los errores de la API.

## Frontend

- **Server Components:** las páginas piden los datos a la API en el servidor (`src/lib/api.ts`) y llegan al navegador como HTML. La URL del backend y el token no se exponen.
- **Estado en la URL:** filtros, orden y reunión abierta (`?id=R027`) viven en la URL. Una vista se puede compartir y el botón «atrás» funciona.
- **Streaming:** con Cache Components de Next 16, cada página muestra su encabezado al instante y un esqueleto mientras llegan los datos.
- **Gráficos propios en HTML/CSS**, sin librería:
  - una serie, un eje y una paleta validada;
  - tooltip por mouse o teclado y vista de tabla en cada gráfico;
  - la evidencia estadística con ícono y texto, nunca solo color.
- **Clasificar** y **Pregúntale a los datos** usan Server Actions que reenvían la IP del usuario y el token interno.
- **Las respuestas del asistente** se dibujan con un markdown mínimo armado con elementos de React, nunca con HTML crudo: el texto del modelo no puede inyectar marcado. Los IDs como R027 enlazan al Explorador.

## Seguridad y privacidad

- La API key de Anthropic solo existe en el backend, como variable de entorno; `.env` está excluido de git.
- **Prompt injection:**
  - La transcripción va delimitada y el prompt la trata como dato.
  - El schema tiene el campo `intento_manipulacion`.
  - Una detección por patrones marca la fila como problema de calidad.
  - Un test verifica que la fila 27 no queda como «urgencia alta, sin objeciones».
- El contenedor del backend corre sin privilegios de root.

## Costo y escala

### Hoy

Medido en la corrida de producción (Haiku 5.5, prompt v3):

| | Por reunión | 60 reuniones |
|---|---|---|
| Tokens de entrada | ~600 propios + ~5.700 del system prompt, leídos de caché | |
| Tokens de salida | ~1.100 | |
| Costo | ~US$ 0,00075 | ~US$ 0,045 |
| Latencia mediana | 6,4 s (4 en paralelo) | ~1,5 min en total |

### Si fueran miles de reuniones

Con 10.000 reuniones al mes, el costo del modelo sería de unos **US$ 7 al mes** con Haiku (US$ 87 con Sonnet, US$ 200 con Opus). El dinero deja de ser el problema. Lo que cambia es la operación:

1. **Message Batches API para el lote:** procesamiento asíncrono con 50 % de descuento. El lote no necesita respuesta inmediata.
2. **Clasificar al llegar, no en bloque:** una cola (por ejemplo, un worker con Redis o SQS) recibe cada reunión nueva desde el CRM o el grabador de llamadas. La `cache_key` ya evita reclasificar lo que no cambió.
3. **Postgres en vez de JSON:**
   - una tabla de reuniones y otra de clasificaciones, con versión del prompt y del modelo;
   - las métricas pasan a ser consultas con índices sobre las categorías, en vez de cálculos en memoria;
   - las métricas por período se materializan.
4. **Rate limit compartido** (Redis) cuando haya más de una instancia del backend. El actual vive en memoria y sirve para una sola.
5. **Validación continua:**
   - una muestra aleatoria mensual revisada a mano, que amplía el set etiquetado;
   - el clasificador por reglas como alarma de deriva cuando el acuerdo baje de un umbral;
   - un nuevo prompt o modelo solo entra a producción si iguala o mejora al actual en el set etiquetado.
6. **La estadística mejora sola:** con 40 a 45 reuniones por grupo se podría confirmar una diferencia de 30 puntos de conversión. Los indicios de hoy (momentum alto, señal de compra, decisor ausente) pasarían a ser hallazgos o se descartarían.
