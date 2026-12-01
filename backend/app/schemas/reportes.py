from datetime import datetime
from typing import List, Optional
from app.schemas.base import BaseSchema


class ReporteFiltrosAplicados(BaseSchema):
    fecha_inicio: Optional[str] = None
    fecha_fin: Optional[str] = None
    estado: Optional[str] = None
    id_almacen: Optional[int] = None
    id_departamento: Optional[int] = None
    search: Optional[str] = None
    generado_en: datetime
    generado_por: str


class SerieMensualItem(BaseSchema):
    periodo: str  # YYYY-MM
    cantidad_registros: int
    total_unidades: int
    registros_secundarios: int = 0  # anuladas en recepciones, cerradas en solicitudes
    unidades_secundarias: int = 0   # despachadas en solicitudes


class DistribucionGrupoItem(BaseSchema):
    clave: str
    etiqueta: str
    sub_etiqueta: Optional[str] = None
    cantidad_registros: int
    total_unidades: int
    porcentaje_unidades: float = 0.0
    unidades_despachadas: Optional[int] = None


class TopProductoReporteItem(BaseSchema):
    id_producto: int
    codigo: str
    nombre: str
    categoria: str
    unidad_medida: str
    frecuencia_registros: int
    cantidad_total: int
    cantidad_secundaria: int = 0  # ej. cantidad_despachada o cantidad_danada


# -----------------------------------------------------------------------------
# REPORTE ANALÍTICO DE RECEPCIONES
# -----------------------------------------------------------------------------

class RecepcionReporteResumen(BaseSchema):
    total_recepciones: int
    total_completadas: int
    total_anuladas: int
    total_borradores: int
    tasa_anulacion_pct: float
    total_lineas_producto: int
    total_unidades_recibidas: int
    total_unidades_anuladas: int
    promedio_unidades_por_recepcion: float
    productos_distintos: int
    almacenes_activos: int


class RecepcionReporteFila(BaseSchema):
    id: int
    numero_recepcion: str
    fecha_recepcion: datetime
    estado: str
    almacen_nombre: str
    almacen_tipo: str
    empleado_receptor: str
    departamento_receptor: str
    cantidad_items: int
    total_unidades: int
    items_conforme: int
    items_observados: int
    observaciones: Optional[str] = None


class RecepcionReporteResponse(BaseSchema):
    filtros: ReporteFiltrosAplicados
    resumen: RecepcionReporteResumen
    por_estado_producto: List[DistribucionGrupoItem]
    por_almacen: List[DistribucionGrupoItem]
    serie_mensual: List[SerieMensualItem]
    top_productos: List[TopProductoReporteItem]
    registros: List[RecepcionReporteFila]


# -----------------------------------------------------------------------------
# REPORTE ANALÍTICO DE SOLICITUDES Y DESPACHO
# -----------------------------------------------------------------------------

class SolicitudReporteTiemposSLA(BaseSchema):
    promedio_horas_aprobacion_director: Optional[float] = None
    promedio_horas_aceptacion_infra: Optional[float] = None
    promedio_horas_despacho: Optional[float] = None
    promedio_horas_cierre_entrega: Optional[float] = None
    promedio_horas_ciclo_total: Optional[float] = None
    muestras_ciclo_completo: int = 0


class SolicitudReporteResumen(BaseSchema):
    total_solicitudes: int
    total_abiertas: int
    total_pendientes_director: int
    total_en_proceso: int
    total_entrega_en_camino: int
    total_cerradas: int
    tasa_cierre_pct: float
    total_unidades_solicitadas: int
    total_unidades_despachadas: int
    tasa_cumplimiento_pct: float
    departamentos_solicitantes: int
    productos_distintos: int
    tiempos_sla: SolicitudReporteTiemposSLA


class SolicitudReporteFila(BaseSchema):
    id: int
    numero_solicitud: str
    fecha_solicitud: datetime
    departamento_solicitante: str
    solicitante: str
    cargo_solicitante: str
    estado: str
    aprobada_por_director: bool
    director_aprueba: Optional[str] = None
    director_infraestructura: Optional[str] = None
    usuario_despacha: Optional[str] = None
    usuario_recibe: Optional[str] = None
    fecha_aprobacion_director: Optional[datetime] = None
    fecha_aceptacion_infraestructura: Optional[datetime] = None
    fecha_despacho: Optional[datetime] = None
    fecha_cierre: Optional[datetime] = None
    horas_ciclo_total: Optional[float] = None
    cantidad_items: int
    unidades_solicitadas: int
    unidades_despachadas: int
    cumplimiento_pct: float
    motivo_justificacion: Optional[str] = None


class SolicitudReporteResponse(BaseSchema):
    filtros: ReporteFiltrosAplicados
    resumen: SolicitudReporteResumen
    por_estado: List[DistribucionGrupoItem]
    por_departamento: List[DistribucionGrupoItem]
    por_almacen_despacho: List[DistribucionGrupoItem]
    serie_mensual: List[SerieMensualItem]
    top_productos: List[TopProductoReporteItem]
    registros: List[SolicitudReporteFila]
