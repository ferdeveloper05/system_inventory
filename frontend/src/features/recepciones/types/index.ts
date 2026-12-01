export interface ProductoSimple {
  id: number;
  codigo: string;
  nombre: string;
  descripcion?: string;
  unidad_medida: string;
  id_categoria: number;
  id_almacen_predeterminado?: number;
  categoria?: {
    id: number;
    nombre: string;
    codigo: string;
  };
  almacen_predeterminado?: {
    id: number;
    codigo: string;
    nombre: string;
    tipo: string;
  };
}

export interface DetalleRecepcion {
  id?: number;
  id_recepcion?: number;
  id_producto: number;
  cantidad_recibida: number;
  estado_producto?: 'CONFORME' | 'DANADO' | 'INCOMPLETO' | string;
  observaciones?: string;
  producto?: ProductoSimple;
}

export interface AlmacenRef {
  id: number;
  codigo: string;
  nombre: string;
  tipo: string;
  ubicacion: string;
  capacidad?: number;
}

export interface EmpleadoRef {
  id: number;
  nombre: string;
  apellido: string;
  email: string;
  cargo: string;
  id_departamento: number;
  departamento?: {
    id: number;
    nombre: string;
  };
}

export interface Recepcion {
  id: number;
  numero_recepcion: string;
  id_orden_compra?: number;
  id_almacen: number;
  id_empleado_recibe: number;
  fecha_recepcion: string;
  estado: 'COMPLETADA' | 'BORRADOR' | 'ANULADA' | string;
  observaciones?: string;
  created_at: string;
  almacen?: AlmacenRef;
  empleado_recibe?: EmpleadoRef;
  detalles: DetalleRecepcion[];
}

export interface DetalleRecepcionInput {
  id_producto: number;
  cantidad_recibida: number;
  estado_producto?: string;
  observaciones?: string;
}

export interface RecepcionCreatePayload {
  numero_recepcion: string;
  id_orden_compra?: number;
  id_almacen: number;
  id_empleado_recibe: number;
  estado: string;
  observaciones?: string;
  detalles: DetalleRecepcionInput[];
}

export interface RecepcionUpdatePayload {
  numero_recepcion?: string;
  id_orden_compra?: number;
  id_almacen?: number;
  id_empleado_recibe?: number;
  estado?: string;
  observaciones?: string;
  detalles?: DetalleRecepcionInput[];
}

export interface RecepcionStats {
  total_recepciones: number;
  total_items_recibidos: number;
  total_completadas: number;
  total_anuladas: number;
  recepciones_hoy: number;
}

export interface RecepcionFilterParams {
  search?: string;
  id_almacen?: number;
  estado?: string;
  skip?: number;
  limit?: number;
}

export interface ReporteFiltrosAplicados {
  fecha_inicio?: string;
  fecha_fin?: string;
  estado?: string;
  id_almacen?: number;
  search?: string;
  generado_en: string;
  generado_por: string;
}

export interface SerieMensualItem {
  periodo: string;
  cantidad_registros: number;
  total_unidades: number;
  registros_secundarios: number;
  unidades_secundarias: number;
}

export interface DistribucionGrupoItem {
  clave: string;
  etiqueta: string;
  sub_etiqueta?: string;
  cantidad_registros: number;
  total_unidades: number;
  porcentaje_unidades: number;
}

export interface TopProductoReporteItem {
  id_producto: number;
  codigo: string;
  nombre: string;
  categoria: string;
  unidad_medida: string;
  frecuencia_registros: number;
  cantidad_total: number;
  cantidad_secundaria: number;
}

export interface RecepcionReporteResumen {
  total_recepciones: number;
  total_completadas: number;
  total_anuladas: number;
  total_borradores: number;
  tasa_anulacion_pct: number;
  total_lineas_producto: number;
  total_unidades_recibidas: number;
  total_unidades_anuladas: number;
  promedio_unidades_por_recepcion: number;
  productos_distintos: number;
  almacenes_activos: number;
}

export interface RecepcionReporteFila {
  id: number;
  numero_recepcion: string;
  fecha_recepcion: string;
  estado: string;
  almacen_nombre: string;
  almacen_tipo: string;
  empleado_receptor: string;
  departamento_receptor: string;
  cantidad_items: number;
  total_unidades: number;
  items_conforme: number;
  items_observados: number;
  observaciones?: string;
}

export interface RecepcionReporteResponse {
  filtros: ReporteFiltrosAplicados;
  resumen: RecepcionReporteResumen;
  por_estado_producto: DistribucionGrupoItem[];
  por_almacen: DistribucionGrupoItem[];
  serie_mensual: SerieMensualItem[];
  top_productos: TopProductoReporteItem[];
  registros: RecepcionReporteFila[];
}

export interface RecepcionReporteParams {
  fecha_inicio?: string;
  fecha_fin?: string;
  id_almacen?: number;
  estado?: string;
  search?: string;
}
