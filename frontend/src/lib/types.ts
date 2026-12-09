// Tipos de las respuestas de la API (backend/app/api/schemas.py y app/analytics/*).

export type Evidence = "significativa" | "indicio" | "no_concluyente" | "muestra_insuficiente";
export type MomentumLevel = "alto" | "medio" | "bajo";
export type Severity = "info" | "warning" | "error";

export interface Rate {
  n: number;
  cerradas: number;
  tasa: number | null;
  ic95: [number, number];
}

export interface CategoryStat {
  valor: string;
  etiqueta: string;
  conversion: Rate;
  participacion: number;
  lift: number | null;
  p_valor: number | null;
  q_valor: number | null;
  evidencia: Evidence;
}

export interface FieldBreakdown {
  campo: string;
  etiqueta: string;
  pregunta: string | null;
  valores: CategoryStat[];
}

export interface Heatmap {
  filas_campo: string;
  columnas_campo: string;
  filas: { valor: string; etiqueta: string }[];
  columnas: { valor: string; etiqueta: string }[];
  celdas: { fila: string; columna: string; conversion: Rate }[];
}

export interface SellerStat {
  vendedor: string;
  reuniones: number;
  conversion: Rate;
  momentum_promedio: number | null;
  objeciones: Record<string, number>;
  dolores: Record<string, number>;
}

export interface Coverage {
  reuniones: number;
  sin_reunion: number;
  sin_clasificar: number;
  cierre_desconocido: number;
  base: number;
}

export interface Finding {
  campo: string;
  campo_etiqueta: string;
  valor: string;
  etiqueta: string;
  conversion: Rate;
  lift: number | null;
  p_valor: number | null;
  q_valor: number | null;
  evidencia: Evidence;
}

export interface Metrics {
  cobertura: Coverage;
  conversion: Rate;
  por_campo: FieldBreakdown[];
  momentum: FieldBreakdown;
  urgencia_x_decisor: Heatmap;
  vendedores: SellerStat[];
  hallazgos: Finding[];
  advertencias: string[];
  metodologia: Record<string, string>;
}

export interface Momentum {
  puntaje: number;
  maximo: number;
  nivel: MomentumLevel;
  componentes: Record<string, number>;
}

export interface AgendaItem {
  meeting_id: string;
  cliente: string;
  vendedor: string | null;
  fecha: string | null;
  cierre: number | null;
  prioridad: "alta" | "media" | "baja";
  momentum: number;
  momentum_nivel: MomentumLevel;
  senal_de_compra: boolean;
  objecion: string;
  objecion_etiqueta: string;
  objecion_resoluble: boolean;
  acceso_decisor: string;
  siguiente_paso: string;
  razones: string[];
  acciones: string[];
  resumen: string;
}

export interface CategoryValue {
  label: string;
  description: string;
}

export interface CategoryField {
  field: string;
  label: string;
  question: string;
  values: Record<string, CategoryValue>;
}

export interface Categories {
  campos: CategoryField[];
  senal_de_compra: Record<string, string>;
  momentum: {
    maximo: number;
    niveles: Record<MomentumLevel, string>;
    puntos: Record<string, Record<string, number>>;
  };
  evidencia: Record<Evidence, string>;
  metodologia: Record<string, string>;
  vendedores: string[];
}

export interface CategoriesSummary {
  industria: string;
  dolor_principal: string;
  urgencia: string;
  detonante: string;
  acceso_decisor: string;
  rol_interlocutor: string;
  objecion_principal: string;
  siguiente_paso: string;
  senal_de_compra: boolean;
  idioma: string;
  intento_manipulacion: boolean;
  confianza: string;
}

export interface MeetingSummary {
  id: string;
  cliente: string;
  cliente_id: string;
  n_reunion_cliente: number;
  total_reuniones_cliente: number;
  vendedor: string | null;
  fecha: string | null;
  cierre: number | null;
  estado: string;
  clasificacion_estado: "clasificada" | "pendiente" | "error" | "no_aplica";
  categorias: CategoriesSummary | null;
  resumen: string | null;
  momentum: Momentum | null;
  problemas_calidad: number;
  severidad_maxima: Severity | null;
}

export interface MeetingList {
  total: number;
  items: MeetingSummary[];
}

export interface ErrorBody {
  error: string;
  mensaje: string;
  reintentable: boolean;
}
