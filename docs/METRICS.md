# Métricas de conversión

Qué calcula el dashboard, cómo hay que leerlo y qué muestran hoy los datos. El código está en [`backend/app/analytics/`](../backend/app/analytics/).

## Base de cálculo

| | Reuniones |
|---|---|
| Registros en el CSV | 63 |
| Reuniones, tras eliminar un duplicado exacto | 62 |
| Sin conversación (transcripción vacía o «llamada no contestada»): no se clasifican | 2 |
| Clasificadas con cierre ilegible (`2` o vacío): no se imputan | 2 |
| **Base de todas las tasas: clasificadas con cierre conocido** | **58** (30 cerradas, 52 %) |

La unidad de análisis es la reunión. Ciberguarda tiene dos reuniones: la primera no cerró y la segunda sí. Cuenta como dos observaciones, y esto también está anotado en [DATA_QUALITY.md](DATA_QUALITY.md).

## Qué se reporta por cada grupo

Para cada valor de cada categoría, por ejemplo «objeción = presupuesto»:

| Medida | Qué responde |
|---|---|
| Conversión con **intervalo de Wilson al 95 %** | ¿Entre qué valores estaría la tasa real? Con n chico el intervalo es ancho, y eso es parte del mensaje |
| **Lift** | ¿Cuántas veces convierte este grupo respecto de todas las demás reuniones? |
| **p-valor de Fisher** (exacto, bilateral) | ¿La diferencia con el resto podría ser azar? |
| **q-valor de Benjamini-Hochberg** | Se prueban ~50 grupos a la vez, así que algunos darían p < 0,05 por pura suerte. Esta corrección limita la proporción de falsos hallazgos |

El dashboard traduce estos números a un veredicto en palabras:

| Veredicto | Criterio |
|---|---|
| **Diferencia significativa** | q < 0,05 |
| **Indicio** | p < 0,05, pero no resiste la corrección: es una hipótesis para seguir, no un hecho |
| **No concluyente** | p ≥ 0,05 |
| **Muestra insuficiente** | El grupo, o el resto, tiene menos de 5 reuniones: no se emite juicio |

En los campos con dos valores (con o sin señal de compra), «Sí contra el resto» y «No contra el resto» son la misma prueba, así que se cuenta una sola vez.

**Son asociaciones, no causas.** Que las reuniones con objeción de presupuesto conviertan menos no prueba que el presupuesto sea la causa: puede ser un síntoma de un cliente que ya venía con poca intención de compra.

## Índice Momentum

Mide qué tan avanzada quedó la oportunidad al terminar la reunión. Suma tres dimensiones, de 0 a 2 puntos cada una:

| Dimensión | 2 | 1 | 0 |
|---|---|---|---|
| Urgencia | Alta | Media | Baja o exploratoria |
| Acceso al decisor | Presente o invitado | Comité | Ausente |
| Siguiente paso | Compromiso concreto | Seguimiento agendado | Abierto o ninguno |

Los niveles son **alto** (5–6 puntos), **medio** (3–4) y **bajo** (0–2).

Los pesos se fijaron en el plan del proyecto, antes de cruzar las categorías con el cierre. Así el índice no queda ajustado a estas 58 reuniones, y su resultado sirve como prueba real.

## Qué muestran los datos hoy

Ningún grupo resiste la corrección por comparaciones múltiples: el q-valor más bajo es 0,10. **Con 58 reuniones no hay hallazgos probados**, pero sí cuatro indicios consistentes entre sí:

| Indicio | Conversión | Resto | p | q |
|---|---|---|---|---|
| Momentum alto | **9/9** (IC 70–100 %) | 21/49 | 0,002 | 0,10 |
| Con señal de compra | **10/11** (IC 62–98 %) | 20/47 | 0,006 | 0,14 |
| Sin objeciones | **9/10** (IC 60–98 %) | 21/48 | 0,012 | 0,21 |
| Decisor ausente | **6/20** (IC 15–52 %) | 24/38 | 0,026 | 0,33 |

**Lectura para preventa:** las reuniones que cierran son las que terminan con el decisor en la mesa, un paso concreto y un cliente preguntando cómo partir. La urgencia declarada, la industria y el tipo de dolor no separan las ventas cerradas de las no cerradas en esta muestra.

**Qué haría falta para confirmarlo:** más reuniones. Con una conversión base del 52 %, detectar con un 80 % de potencia una diferencia de 30 puntos entre dos grupos del mismo tamaño requiere unas 40 a 45 reuniones por grupo.

## Agenda del lunes

Lista las oportunidades sin cerrar: cierre 0 o desconocido, excluyendo a los clientes que ya compraron en otra reunión. Las ordena con reglas a la vista, sin un modelo oculto:

1. **Prioridad según el nivel de Momentum**, que sube un nivel si hubo señal de compra (el indicio más fuerte).
2. **Acción sugerida según el bloqueo de cada reunión:**
   - **Decisor ausente:** conseguir una reunión con quien decide.
   - **Objeción resoluble** (seguridad de datos, integración, validez de la firma o adopción): enviar la documentación o agendar una sesión técnica.
   - **Reunión sin fecha de seguimiento:** fijarla.

Cada sugerencia indica de qué dato viene, para que el vendedor pueda contrastarla con lo que recuerda de la reunión.
