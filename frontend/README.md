# Frontend: dashboard de reuniones comerciales

Dashboard en Next.js (App Router) que muestra la clasificación de las reuniones y su relación con el cierre. Todos los datos vienen de la API de FastAPI en [`../backend`](../backend). El frontend no calcula métricas por su cuenta: solo las presenta.

## Requisitos

- Node.js 20 o superior.
- El backend corriendo (por defecto en `http://localhost:8000`).

## Puesta en marcha

```bash
npm install
cp .env.example .env.local   # ajusta API_URL si el backend no está en localhost:8000
npm run dev
```

Abre <http://localhost:3000>.

| Variable  | Para qué sirve                                                                                     | Valor por defecto       |
| --------- | -------------------------------------------------------------------------------------------------- | ----------------------- |
| `API_URL` | URL del backend. Solo la usa el servidor de Next.js; el navegador nunca habla directo con la API. | `http://localhost:8000` |
| `INTERNAL_API_TOKEN` | Secreto compartido con el backend. Con él, solo este servidor puede usar las funciones en vivo (clasificar y preguntar). En local puede quedar vacío. | vacío |

## Scripts

| Comando         | Qué hace                         |
| --------------- | -------------------------------- |
| `npm run dev`   | Servidor de desarrollo.          |
| `npm run build` | Build de producción.             |
| `npm start`     | Sirve el build de producción.    |
| `npm run lint`  | ESLint.                          |

## Vistas

- **Resumen** (`/`): la conversión general con su intervalo de confianza, la cobertura de los datos, las advertencias por muestra chica, los hallazgos y un adelanto de la agenda.
- **Qué mueve la venta** (`/que-mueve-la-venta`): la tasa de cierre por categoría.
  - Cada barra trae el intervalo de Wilson, una línea de referencia en la conversión general y una etiqueta de evidencia.
  - Incluye el mapa de calor urgencia × acceso al decisor y el índice de Momentum.
- **Agenda del lunes** (`/agenda`): las oportunidades abiertas, priorizadas, con las razones y las acciones sugeridas.
- **Vendedores** (`/vendedores`): la conversión de cada vendedor con su intervalo, y las objeciones y dolores más frecuentes de su cartera.
- **Explorador** (`/reuniones`): la tabla de reuniones con filtros y orden. Al abrir una (`?id=R027`) aparece un panel lateral con:
  - las categorías y la cita que respalda cada una;
  - la transcripción con esas citas resaltadas;
  - los problemas de datos de la fila.
- **Pregúntale a los datos** (`/preguntar`): un chat sobre los datos. Una server action envía la pregunta y el historial reciente a `POST /api/ask`. Bajo cada respuesta se ve qué herramientas consultó el modelo, con su entrada, y los IDs de reunión enlazan al Explorador.
- **Clasificar reunión** (`/clasificar`): pegas una transcripción y una server action la envía a `POST /api/classify`. El navegador no conoce la URL del backend, y la acción reenvía la IP del usuario para que el límite por minuto sea por persona.
- **Calidad de datos** (`/calidad`): el embudo de filas a base del análisis y cada problema detectado con su decisión.
- **Validación del LLM** (`/validacion`): incluye:
  - la exactitud contra el set etiquetado a mano (ajuste y prueba);
  - la comparación de modelos y prompts con su costo y latencia;
  - la estabilidad entre corridas y el acuerdo con el clasificador por reglas.

## Decisiones de diseño

- **Filtros en la URL:** una vista filtrada se puede compartir, el botón «atrás» funciona y los filtros se conservan al cambiar de sección.
- **Datos desde el servidor:** las páginas son Server Components que consultan la API (ver [`src/lib/api.ts`](src/lib/api.ts)). Si el backend está caído, lento o devuelve un error, la página muestra un aviso explicativo en vez de romperse.
- **Gráficos propios en HTML/CSS:** no se usa una librería de gráficos.
  - Hay una sola serie y un solo eje.
  - Cada gráfico tiene tooltip, se puede recorrer con el teclado y tiene una vista de tabla.
  - La evidencia estadística se muestra con ícono y texto, no solo con color.
- **Honestidad estadística en la interfaz:**
  - Cada tasa va acompañada de su intervalo y de su n.
  - Los grupos con menos de 5 reuniones se marcan como insuficientes.
  - Los hallazgos que no resisten la corrección por comparaciones múltiples se presentan como indicios, no como conclusiones.

## Estructura

```
src/
  app/                  rutas (una carpeta por vista), layout y error.tsx
  components/           barra de filtros, navegación, piezas de UI
  components/charts/    barras de conversión, mapa de calor, alternador gráfico/tabla
  lib/                  cliente de la API, tipos, filtros y formato
```
