import json
from collections import defaultdict
from datetime import datetime, time, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.acceso import Empleados, Usuarios
from app.models.catalogo import Almacenes, Productos
from app.models.compras import Detalle_recepcion, Recepciones
from app.models.solicitudes import Detalle_solicitud, Solicitudes
from app.schemas.reportes import (
    DistribucionGrupoItem,
    RecepcionReporteFila,
    RecepcionReporteResponse,
    RecepcionReporteResumen,
    ReporteFiltrosAplicados,
    SerieMensualItem,
    SolicitudReporteFila,
    SolicitudReporteResponse,
    SolicitudReporteResumen,
    SolicitudReporteTiemposSLA,
    TopProductoReporteItem,
)
from app.services.solicitud_service import (
    check_es_administrador,
    es_director,
    get_user_department_id,
    solicitud_service,
    user_es_de_infraestructura,
)
from app.utils.export_utils import ExcelSheet, build_csv_bytes, build_xlsx_bytes
from app.utils.pdf_utils import PDFReportBuilder, PdfKpiCard


def _parse_date_bounds(
    fecha_inicio: Optional[str], fecha_fin: Optional[str]
) -> Tuple[Optional[datetime], Optional[datetime]]:
    """Convierte cadenas YYYY-MM-DD (o ISO) a límites UTC naive [00:00:00, 23:59:59.999999]."""
    dt_start: Optional[datetime] = None
    dt_end: Optional[datetime] = None

    if fecha_inicio and fecha_inicio.strip():
        raw = fecha_inicio.strip()
        try:
            if "T" in raw:
                dt_start = datetime.fromisoformat(raw.replace("Z", "+00:00")).replace(tzinfo=None)
            else:
                parsed = datetime.strptime(raw[:10], "%Y-%m-%d").date()
                dt_start = datetime.combine(parsed, time.min)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Formato inválido para fecha_inicio '{fecha_inicio}'. Use YYYY-MM-DD.",
            )

    if fecha_fin and fecha_fin.strip():
        raw = fecha_fin.strip()
        try:
            if "T" in raw:
                dt_end = datetime.fromisoformat(raw.replace("Z", "+00:00")).replace(tzinfo=None)
            else:
                parsed = datetime.strptime(raw[:10], "%Y-%m-%d").date()
                dt_end = datetime.combine(parsed, time.max)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Formato inválido para fecha_fin '{fecha_fin}'. Use YYYY-MM-DD.",
            )

    if dt_start and dt_end and dt_start > dt_end:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El rango de fechas es inválido: fecha_inicio no puede ser posterior a fecha_fin.",
        )

    return dt_start, dt_end


def _to_naive_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Normaliza un datetime a naive UTC para cálculos seguros de duración."""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _diff_hours(start: Optional[datetime], end: Optional[datetime]) -> Optional[float]:
    """Retorna la diferencia en horas (>= 0) entre dos fechas."""
    s = _to_naive_utc(start)
    e = _to_naive_utc(end)
    if s is None or e is None:
        return None
    delta = (e - s).total_seconds() / 3600.0
    return round(max(delta, 0.0), 2)


def _fmt_dt(dt: Optional[datetime]) -> str:
    if not dt:
        return ""
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _get_user_display(user: Usuarios) -> str:
    if user.empleado:
        return f"{user.empleado.nombre} {user.empleado.apellido} ({user.username})"
    return user.username


class ReporteService:
    """Servicio de analítica agregada y exportación multi-formato para estudios futuros."""

    # =========================================================================
    # 1. REPORTES DE RECEPCIONES (ENTRADAS)
    # =========================================================================

    def _query_recepciones(
        self,
        db: Session,
        fecha_inicio: Optional[str] = None,
        fecha_fin: Optional[str] = None,
        id_almacen: Optional[int] = None,
        estado: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[Recepciones]:
        dt_start, dt_end = _parse_date_bounds(fecha_inicio, fecha_fin)

        query = db.query(Recepciones).options(
            joinedload(Recepciones.almacen),
            joinedload(Recepciones.empleado_recibe).joinedload(Empleados.departamento),
            selectinload(Recepciones.detalles)
            .joinedload(Detalle_recepcion.producto)
            .joinedload(Productos.categoria),
        )

        if dt_start:
            query = query.filter(Recepciones.fecha_recepcion >= dt_start)
        if dt_end:
            query = query.filter(Recepciones.fecha_recepcion <= dt_end)
        if id_almacen:
            query = query.filter(Recepciones.id_almacen == id_almacen)
        if estado and estado.upper() != "ALL":
            query = query.filter(Recepciones.estado == estado.upper())
        if search and search.strip():
            term = f"%{search.strip().lower()}%"
            query = query.filter(
                or_(
                    func.lower(Recepciones.numero_recepcion).like(term),
                    func.lower(Recepciones.observaciones).like(term),
                )
            )

        return query.order_by(Recepciones.fecha_recepcion.desc()).all()

    def generar_reporte_recepciones(
        self,
        db: Session,
        current_user: Usuarios,
        fecha_inicio: Optional[str] = None,
        fecha_fin: Optional[str] = None,
        id_almacen: Optional[int] = None,
        estado: Optional[str] = None,
        search: Optional[str] = None,
    ) -> RecepcionReporteResponse:
        recepciones = self._query_recepciones(
            db=db,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            id_almacen=id_almacen,
            estado=estado,
            search=search,
        )

        total_recepciones = len(recepciones)
        total_completadas = sum(1 for r in recepciones if (r.estado or "").upper() == "COMPLETADA")
        total_anuladas = sum(1 for r in recepciones if (r.estado or "").upper() == "ANULADA")
        total_borradores = sum(1 for r in recepciones if (r.estado or "").upper() == "BORRADOR")
        tasa_anulacion_pct = round((total_anuladas / total_recepciones) * 100, 2) if total_recepciones > 0 else 0.0

        total_lineas = 0
        total_unidades_recibidas = 0
        total_unidades_anuladas = 0
        productos_unicos: set[int] = set()
        almacenes_unicos: set[int] = set()

        # Agregadores
        estado_prod_agg: Dict[str, Dict[str, int]] = defaultdict(lambda: {"regs": 0, "uds": 0})
        almacen_agg: Dict[int, Dict[str, Any]] = {}
        mensual_agg: Dict[str, Dict[str, int]] = defaultdict(
            lambda: {"regs": 0, "uds": 0, "anuladas": 0, "uds_anuladas": 0}
        )
        prod_agg: Dict[int, Dict[str, Any]] = {}
        filas: List[RecepcionReporteFila] = []

        for r in recepciones:
            estado_rec = (r.estado or "COMPLETADA").upper()
            es_anulada = estado_rec == "ANULADA"
            almacen_nombre = r.almacen.nombre if r.almacen else f"Almacén #{r.id_almacen}"
            almacen_tipo = r.almacen.tipo if r.almacen else "GENERAL"
            empleado_nombre = (
                f"{r.empleado_recibe.nombre} {r.empleado_recibe.apellido}"
                if r.empleado_recibe
                else f"Empleado #{r.id_empleado_recibe}"
            )
            depto_nombre = (
                r.empleado_recibe.departamento.nombre
                if r.empleado_recibe and r.empleado_recibe.departamento
                else "Sin Departamento"
            )

            periodo = r.fecha_recepcion.strftime("%Y-%m") if r.fecha_recepcion else "Sin Fecha"
            mensual_agg[periodo]["regs"] += 1
            if es_anulada:
                mensual_agg[periodo]["anuladas"] += 1

            detalles = r.detalles or []
            uds_rec = sum(d.cantidad_recibida or 0 for d in detalles)
            items_conforme = sum(1 for d in detalles if (d.estado_producto or "CONFORME").upper() == "CONFORME")
            items_observados = len(detalles) - items_conforme

            total_lineas += len(detalles)
            if es_anulada:
                total_unidades_anuladas += uds_rec
                mensual_agg[periodo]["uds_anuladas"] += uds_rec
            else:
                total_unidades_recibidas += uds_rec
                mensual_agg[periodo]["uds"] += uds_rec
                almacenes_unicos.add(r.id_almacen)

            if r.id_almacen not in almacen_agg:
                almacen_agg[r.id_almacen] = {
                    "clave": str(r.id_almacen),
                    "etiqueta": almacen_nombre,
                    "sub_etiqueta": almacen_tipo,
                    "regs": 0,
                    "uds": 0,
                }
            if not es_anulada:
                almacen_agg[r.id_almacen]["regs"] += 1
                almacen_agg[r.id_almacen]["uds"] += uds_rec

            for d in detalles:
                cant = d.cantidad_recibida or 0
                est_item = (d.estado_producto or "CONFORME").upper()
                if not es_anulada:
                    estado_prod_agg[est_item]["regs"] += 1
                    estado_prod_agg[est_item]["uds"] += cant

                productos_unicos.add(d.id_producto)
                if not es_anulada:
                    if d.id_producto not in prod_agg:
                        prod = d.producto
                        prod_agg[d.id_producto] = {
                            "id_producto": d.id_producto,
                            "codigo": prod.codigo if prod else f"SKU-{d.id_producto}",
                            "nombre": prod.nombre if prod else f"Producto #{d.id_producto}",
                            "categoria": prod.categoria.nombre if prod and prod.categoria else "Sin Categoría",
                            "unidad_medida": prod.unidad_medida if prod else "UNIDAD",
                            "frecuencia_registros": 0,
                            "cantidad_total": 0,
                            "cantidad_secundaria": 0,
                        }
                    prod_agg[d.id_producto]["frecuencia_registros"] += 1
                    prod_agg[d.id_producto]["cantidad_total"] += cant
                    if est_item != "CONFORME":
                        prod_agg[d.id_producto]["cantidad_secundaria"] += cant

            filas.append(
                RecepcionReporteFila(
                    id=r.id,
                    numero_recepcion=r.numero_recepcion,
                    fecha_recepcion=r.fecha_recepcion,
                    estado=estado_rec,
                    almacen_nombre=almacen_nombre,
                    almacen_tipo=almacen_tipo,
                    empleado_receptor=empleado_nombre,
                    departamento_receptor=depto_nombre,
                    cantidad_items=len(detalles),
                    total_unidades=uds_rec,
                    items_conforme=items_conforme,
                    items_observados=items_observados,
                    observaciones=r.observaciones,
                )
            )

        base_unidades = total_unidades_recibidas or 1
        por_estado_producto = [
            DistribucionGrupoItem(
                clave=k,
                etiqueta=k,
                cantidad_registros=v["regs"],
                total_unidades=v["uds"],
                porcentaje_unidades=round((v["uds"] / base_unidades) * 100, 2) if total_unidades_recibidas > 0 else 0.0,
            )
            for k, v in sorted(estado_prod_agg.items(), key=lambda x: x[1]["uds"], reverse=True)
        ]

        por_almacen = [
            DistribucionGrupoItem(
                clave=v["clave"],
                etiqueta=v["etiqueta"],
                sub_etiqueta=v["sub_etiqueta"],
                cantidad_registros=v["regs"],
                total_unidades=v["uds"],
                porcentaje_unidades=round((v["uds"] / base_unidades) * 100, 2) if total_unidades_recibidas > 0 else 0.0,
            )
            for v in sorted(almacen_agg.values(), key=lambda x: x["uds"], reverse=True)
        ]

        serie_mensual = [
            SerieMensualItem(
                periodo=p,
                cantidad_registros=vals["regs"],
                total_unidades=vals["uds"],
                registros_secundarios=vals["anuladas"],
                unidades_secundarias=vals["uds_anuladas"],
            )
            for p, vals in sorted(mensual_agg.items(), key=lambda x: x[0])
        ]

        top_productos = [
            TopProductoReporteItem(**p)
            for p in sorted(prod_agg.values(), key=lambda x: x["cantidad_total"], reverse=True)[:15]
        ]

        promedio_uds = round(total_unidades_recibidas / total_completadas, 2) if total_completadas > 0 else 0.0

        return RecepcionReporteResponse(
            filtros=ReporteFiltrosAplicados(
                fecha_inicio=fecha_inicio,
                fecha_fin=fecha_fin,
                estado=estado,
                id_almacen=id_almacen,
                search=search,
                generado_en=datetime.now(timezone.utc),
                generado_por=_get_user_display(current_user),
            ),
            resumen=RecepcionReporteResumen(
                total_recepciones=total_recepciones,
                total_completadas=total_completadas,
                total_anuladas=total_anuladas,
                total_borradores=total_borradores,
                tasa_anulacion_pct=tasa_anulacion_pct,
                total_lineas_producto=total_lineas,
                total_unidades_recibidas=total_unidades_recibidas,
                total_unidades_anuladas=total_unidades_anuladas,
                promedio_unidades_por_recepcion=promedio_uds,
                productos_distintos=len(productos_unicos),
                almacenes_activos=len(almacenes_unicos),
            ),
            por_estado_producto=por_estado_producto,
            por_almacen=por_almacen,
            serie_mensual=serie_mensual,
            top_productos=top_productos,
            registros=filas,
        )

    def exportar_recepciones(
        self,
        db: Session,
        current_user: Usuarios,
        formato: str = "xlsx",
        fecha_inicio: Optional[str] = None,
        fecha_fin: Optional[str] = None,
        id_almacen: Optional[int] = None,
        estado: Optional[str] = None,
        search: Optional[str] = None,
    ) -> Tuple[bytes, str, str]:
        """Retorna (contenido_bytes, media_type, filename)."""
        fmt = (formato or "xlsx").strip().lower()
        if fmt not in {"xlsx", "csv", "json", "pdf"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Formato de exportación no soportado. Use: xlsx, csv, json o pdf.",
            )

        reporte = self.generar_reporte_recepciones(
            db=db,
            current_user=current_user,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            id_almacen=id_almacen,
            estado=estado,
            search=search,
        )
        recepciones = self._query_recepciones(
            db=db,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            id_almacen=id_almacen,
            estado=estado,
            search=search,
        )

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")
        base_name = f"reporte_recepciones_{timestamp}"

        if fmt == "pdf":
            pdf_bytes = self._build_recepciones_pdf(reporte, recepciones)
            return pdf_bytes, "application/pdf", f"{base_name}.pdf"

        if fmt == "json":
            # Incluir también el desglose plano por ítem para análisis externo
            detalle_plano = self._build_recepciones_detalle_rows(recepciones)
            payload = reporte.model_dump(mode="json")
            payload["detalle_productos_plano"] = [
                dict(zip(self._RECEPCION_DETALLE_HEADERS, row)) for row in detalle_plano
            ]
            content = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
            return content, "application/json; charset=utf-8", f"{base_name}.json"

        detalle_rows = self._build_recepciones_detalle_rows(recepciones)

        if fmt == "csv":
            content = build_csv_bytes(self._RECEPCION_DETALLE_HEADERS, detalle_rows)
            return content, "text/csv; charset=utf-8", f"{base_name}.csv"

        # XLSX Multi-hoja
        res = reporte.resumen
        resumen_rows: List[List[Any]] = [
            ["Generado en (UTC)", _fmt_dt(reporte.filtros.generado_en)],
            ["Generado por", reporte.filtros.generado_por],
            ["Filtro Fecha Inicio", fecha_inicio or "Todo el histórico"],
            ["Filtro Fecha Fin", fecha_fin or "Actualidad"],
            ["Filtro Estado", estado or "ALL"],
            ["", ""],
            ["Total Recepciones Registradas", res.total_recepciones],
            ["Recepciones Completadas", res.total_completadas],
            ["Recepciones Anuladas", res.total_anuladas],
            ["Tasa de Anulación (%)", res.tasa_anulacion_pct],
            ["Total Líneas de Producto", res.total_lineas_producto],
            ["Total Unidades Recibidas (Válidas)", res.total_unidades_recibidas],
            ["Total Unidades Anuladas", res.total_unidades_anuladas],
            ["Promedio Unidades por Recepción", res.promedio_unidades_por_recepcion],
            ["Productos Distintos Ingresados", res.productos_distintos],
            ["Almacenes Utilizados", res.almacenes_activos],
        ]
        if reporte.por_almacen:
            resumen_rows.append(["", ""])
            resumen_rows.append(["--- DESGLOSE POR ALMACÉN ---", "Unidades Ingresadas"])
            for g in reporte.por_almacen:
                resumen_rows.append([f"{g.etiqueta} ({g.sub_etiqueta or 'GENERAL'})", g.total_unidades])
        if reporte.serie_mensual:
            resumen_rows.append(["", ""])
            resumen_rows.append(["--- SERIE TEMPORAL MENSUAL (YYYY-MM) ---", "Unidades Ingresadas"])
            for s in reporte.serie_mensual:
                resumen_rows.append([f"{s.periodo} ({s.cantidad_registros} recepciones)", s.total_unidades])

        cabecera_headers = [
            "ID",
            "Nº Recepción",
            "Fecha Recepción",
            "Estado",
            "Almacén Destino",
            "Tipo Almacén",
            "Funcionario Receptor",
            "Departamento Receptor",
            "Cant. Ítems",
            "Total Unidades",
            "Ítems Conforme",
            "Ítems Observados",
            "Observaciones",
        ]
        cabecera_rows = [
            [
                f.id,
                f.numero_recepcion,
                _fmt_dt(f.fecha_recepcion),
                f.estado,
                f.almacen_nombre,
                f.almacen_tipo,
                f.empleado_receptor,
                f.departamento_receptor,
                f.cantidad_items,
                f.total_unidades,
                f.items_conforme,
                f.items_observados,
                f.observaciones or "",
            ]
            for f in reporte.registros
        ]

        sheets = [
            ExcelSheet(
                name="Resumen_Ejecutivo",
                title="Reporte Analítico de Entradas y Recepciones",
                subtitle=f"Período: {fecha_inicio or 'Inicio'} a {fecha_fin or 'Hoy'} | Generado por {reporte.filtros.generado_por}",
                headers=["Indicador / Dimensión", "Valor"],
                rows=resumen_rows,
            ),
            ExcelSheet(
                name="Recepciones_Cabecera",
                title="Listado Consolidado de Recepciones",
                headers=cabecera_headers,
                rows=cabecera_rows,
            ),
            ExcelSheet(
                name="Detalle_Productos",
                title="Dataset Normalizado de Ítems Recibidos (Para Estudios y Tablas Dinámicas)",
                headers=self._RECEPCION_DETALLE_HEADERS,
                rows=detalle_rows,
            ),
        ]

        return (
            build_xlsx_bytes(sheets),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"{base_name}.xlsx",
        )

    _RECEPCION_DETALLE_HEADERS = [
        "ID_Recepcion",
        "Numero_Recepcion",
        "Fecha_Recepcion",
        "Anio_Mes",
        "Estado_Recepcion",
        "Almacen_Destino",
        "Tipo_Almacen",
        "Empleado_Receptor",
        "Departamento_Receptor",
        "SKU_Producto",
        "Nombre_Producto",
        "Categoria",
        "Unidad_Medida",
        "Cantidad_Recibida",
        "Estado_Producto",
        "Observaciones_Item",
        "Observaciones_Recepcion",
    ]

    def _build_recepciones_detalle_rows(self, recepciones: List[Recepciones]) -> List[List[Any]]:
        rows: List[List[Any]] = []
        for r in recepciones:
            almacen_nombre = r.almacen.nombre if r.almacen else f"Almacén #{r.id_almacen}"
            almacen_tipo = r.almacen.tipo if r.almacen else "GENERAL"
            empleado_nombre = (
                f"{r.empleado_recibe.nombre} {r.empleado_recibe.apellido}"
                if r.empleado_recibe
                else f"Empleado #{r.id_empleado_recibe}"
            )
            depto_nombre = (
                r.empleado_recibe.departamento.nombre
                if r.empleado_recibe and r.empleado_recibe.departamento
                else "Sin Departamento"
            )
            anio_mes = r.fecha_recepcion.strftime("%Y-%m") if r.fecha_recepcion else ""
            fecha_str = _fmt_dt(r.fecha_recepcion)

            for d in r.detalles or []:
                prod = d.producto
                rows.append(
                    [
                        r.id,
                        r.numero_recepcion,
                        fecha_str,
                        anio_mes,
                        (r.estado or "").upper(),
                        almacen_nombre,
                        almacen_tipo,
                        empleado_nombre,
                        depto_nombre,
                        prod.codigo if prod else f"SKU-{d.id_producto}",
                        prod.nombre if prod else f"Producto #{d.id_producto}",
                        prod.categoria.nombre if prod and prod.categoria else "Sin Categoría",
                        prod.unidad_medida if prod else "UNIDAD",
                        d.cantidad_recibida or 0,
                        (d.estado_producto or "CONFORME").upper(),
                        d.observaciones or "",
                        r.observaciones or "",
                    ]
                )
        return rows

    # =========================================================================
    # 2. REPORTES DE SOLICITUDES Y DESPACHO (SALIDAS & SLA)
    # =========================================================================

    def _query_solicitudes(
        self,
        db: Session,
        current_user: Usuarios,
        fecha_inicio: Optional[str] = None,
        fecha_fin: Optional[str] = None,
        estado: Optional[str] = None,
        id_departamento: Optional[int] = None,
        id_almacen: Optional[int] = None,
        search: Optional[str] = None,
    ) -> List[Solicitudes]:
        dt_start, dt_end = _parse_date_bounds(fecha_inicio, fecha_fin)
        query = solicitud_service.get_query_optimizada(db)

        # Control de acceso idéntico al endpoint de listado
        if not check_es_administrador(current_user):
            if user_es_de_infraestructura(current_user):
                if not es_director(current_user):
                    query = query.filter(
                        or_(
                            or_(
                                (Solicitudes.estado == "Abierto") & (Solicitudes.aprobada_por_director == True),
                                Solicitudes.estado.in_(["En Proceso", "Entrega en Camino", "Cerrado"]),
                            ),
                            Solicitudes.id_departamento_solicitante == get_user_department_id(current_user),
                        )
                    )
            else:
                user_dep_id = get_user_department_id(current_user)
                if user_dep_id:
                    query = query.filter(Solicitudes.id_departamento_solicitante == user_dep_id)
                elif current_user.empleado:
                    query = query.filter(Solicitudes.id_empleado_solicita == current_user.empleado.id)
                else:
                    return []

        if dt_start:
            query = query.filter(Solicitudes.fecha_solicitud >= dt_start)
        if dt_end:
            query = query.filter(Solicitudes.fecha_solicitud <= dt_end)
        if estado and estado.upper() != "ALL":
            query = query.filter(func.lower(Solicitudes.estado) == estado.strip().lower())
        if id_departamento:
            query = query.filter(Solicitudes.id_departamento_solicitante == id_departamento)
        if id_almacen:
            query = query.filter(
                or_(
                    Solicitudes.id_almacen_origen == id_almacen,
                    Solicitudes.detalles.any(Detalle_solicitud.id_almacen_despacho == id_almacen),
                )
            )
        if search and search.strip():
            term = f"%{search.strip().lower()}%"
            query = query.filter(
                or_(
                    func.lower(Solicitudes.numero_solicitud).like(term),
                    func.lower(Solicitudes.motivo_justificacion).like(term),
                    func.lower(Solicitudes.observaciones_despacho).like(term),
                    func.lower(Solicitudes.observaciones_entrega).like(term),
                )
            )

        return query.order_by(Solicitudes.fecha_solicitud.desc()).all()

    @staticmethod
    def _usuario_nombre(u: Optional[Usuarios]) -> Optional[str]:
        if not u:
            return None
        if u.empleado:
            return f"{u.empleado.nombre} {u.empleado.apellido}"
        return u.username

    def generar_reporte_solicitudes(
        self,
        db: Session,
        current_user: Usuarios,
        fecha_inicio: Optional[str] = None,
        fecha_fin: Optional[str] = None,
        estado: Optional[str] = None,
        id_departamento: Optional[int] = None,
        id_almacen: Optional[int] = None,
        search: Optional[str] = None,
    ) -> SolicitudReporteResponse:
        solicitudes = self._query_solicitudes(
            db=db,
            current_user=current_user,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            estado=estado,
            id_departamento=id_departamento,
            id_almacen=id_almacen,
            search=search,
        )

        total_solicitudes = len(solicitudes)
        total_abiertas = sum(1 for s in solicitudes if s.estado == "Abierto")
        total_pendientes_director = sum(1 for s in solicitudes if s.estado == "Abierto" and not s.aprobada_por_director)
        total_en_proceso = sum(1 for s in solicitudes if s.estado == "En Proceso")
        total_entrega_en_camino = sum(1 for s in solicitudes if s.estado == "Entrega en Camino")
        total_cerradas = sum(1 for s in solicitudes if s.estado == "Cerrado")
        tasa_cierre_pct = round((total_cerradas / total_solicitudes) * 100, 2) if total_solicitudes > 0 else 0.0

        total_uds_solicitadas = 0
        total_uds_despachadas = 0
        deptos_unicos: set[str] = set()
        productos_unicos: set[int] = set()

        # Acumuladores de tiempos SLA
        h_aprob: List[float] = []
        h_acept: List[float] = []
        h_desp: List[float] = []
        h_cierre: List[float] = []
        h_total: List[float] = []

        estado_agg: Dict[str, Dict[str, int]] = defaultdict(lambda: {"regs": 0, "sol": 0, "desp": 0})
        depto_agg: Dict[str, Dict[str, int]] = defaultdict(lambda: {"regs": 0, "sol": 0, "desp": 0})
        almacen_agg: Dict[str, Dict[str, Any]] = {}
        mensual_agg: Dict[str, Dict[str, int]] = defaultdict(
            lambda: {"regs": 0, "sol": 0, "cerradas": 0, "desp": 0}
        )
        prod_agg: Dict[int, Dict[str, Any]] = {}
        filas: List[SolicitudReporteFila] = []

        for s in solicitudes:
            depto_nombre = (
                s.departamento_solicitante.nombre
                if s.departamento_solicitante
                else (
                    s.empleado_solicita.departamento.nombre
                    if s.empleado_solicita and s.empleado_solicita.departamento
                    else "Sin Departamento"
                )
            )
            deptos_unicos.add(depto_nombre)
            solicitante_nombre = (
                f"{s.empleado_solicita.nombre} {s.empleado_solicita.apellido}"
                if s.empleado_solicita
                else f"Empleado #{s.id_empleado_solicita}"
            )
            cargo_solicitante = s.empleado_solicita.cargo if s.empleado_solicita else ""

            detalles = s.detalles or []
            uds_sol = sum(d.cantidad_solicitada or 0 for d in detalles)
            uds_desp = sum(d.cantidad_despachada or 0 for d in detalles)
            total_uds_solicitadas += uds_sol
            total_uds_despachadas += uds_desp

            cumpl_pct = round((uds_desp / uds_sol) * 100, 2) if uds_sol > 0 else 0.0

            # Cálculo de SLA
            dh_aprob = _diff_hours(s.fecha_solicitud, s.fecha_aprobacion_director)
            if dh_aprob is not None:
                h_aprob.append(dh_aprob)

            base_acept = s.fecha_aprobacion_director or s.fecha_solicitud
            dh_acept = _diff_hours(base_acept, s.fecha_aceptacion_infraestructura)
            if dh_acept is not None:
                h_acept.append(dh_acept)

            dh_desp = _diff_hours(s.fecha_aceptacion_infraestructura, s.fecha_despacho)
            if dh_desp is not None:
                h_desp.append(dh_desp)

            dh_cierre = _diff_hours(s.fecha_despacho, s.fecha_cierre)
            if dh_cierre is not None:
                h_cierre.append(dh_cierre)

            dh_total = _diff_hours(s.fecha_solicitud, s.fecha_cierre)
            if dh_total is not None:
                h_total.append(dh_total)

            # Agregaciones
            estado_agg[s.estado]["regs"] += 1
            estado_agg[s.estado]["sol"] += uds_sol
            estado_agg[s.estado]["desp"] += uds_desp

            depto_agg[depto_nombre]["regs"] += 1
            depto_agg[depto_nombre]["sol"] += uds_sol
            depto_agg[depto_nombre]["desp"] += uds_desp

            periodo = s.fecha_solicitud.strftime("%Y-%m") if s.fecha_solicitud else "Sin Fecha"
            mensual_agg[periodo]["regs"] += 1
            mensual_agg[periodo]["sol"] += uds_sol
            mensual_agg[periodo]["desp"] += uds_desp
            if s.estado == "Cerrado":
                mensual_agg[periodo]["cerradas"] += 1

            almacenes_vistos_sol: set[str] = set()
            for d in detalles:
                c_sol = d.cantidad_solicitada or 0
                c_desp = d.cantidad_despachada or 0
                productos_unicos.add(d.id_producto)

                if d.id_producto not in prod_agg:
                    prod = d.producto
                    prod_agg[d.id_producto] = {
                        "id_producto": d.id_producto,
                        "codigo": prod.codigo if prod else f"SKU-{d.id_producto}",
                        "nombre": prod.nombre if prod else f"Producto #{d.id_producto}",
                        "categoria": prod.categoria.nombre if prod and prod.categoria else "Sin Categoría",
                        "unidad_medida": prod.unidad_medida if prod else "UNIDAD",
                        "frecuencia_registros": 0,
                        "cantidad_total": 0,
                        "cantidad_secundaria": 0,
                    }
                prod_agg[d.id_producto]["frecuencia_registros"] += 1
                prod_agg[d.id_producto]["cantidad_total"] += c_sol
                prod_agg[d.id_producto]["cantidad_secundaria"] += c_desp

                alm_obj = d.almacen_despacho or s.almacen_origen
                if alm_obj and c_desp > 0:
                    alm_key = str(alm_obj.id)
                    if alm_key not in almacen_agg:
                        almacen_agg[alm_key] = {
                            "clave": alm_key,
                            "etiqueta": alm_obj.nombre,
                            "sub_etiqueta": alm_obj.tipo,
                            "regs": 0,
                            "uds": 0,
                        }
                    if alm_key not in almacenes_vistos_sol:
                        almacen_agg[alm_key]["regs"] += 1
                        almacenes_vistos_sol.add(alm_key)
                    almacen_agg[alm_key]["uds"] += c_desp

            filas.append(
                SolicitudReporteFila(
                    id=s.id,
                    numero_solicitud=s.numero_solicitud,
                    fecha_solicitud=s.fecha_solicitud,
                    departamento_solicitante=depto_nombre,
                    solicitante=solicitante_nombre,
                    cargo_solicitante=cargo_solicitante,
                    estado=s.estado,
                    aprobada_por_director=s.aprobada_por_director,
                    director_aprueba=self._usuario_nombre(s.director_aprueba),
                    director_infraestructura=self._usuario_nombre(s.director_infraestructura),
                    usuario_despacha=self._usuario_nombre(s.usuario_despacha),
                    usuario_recibe=self._usuario_nombre(s.usuario_recibe),
                    fecha_aprobacion_director=s.fecha_aprobacion_director,
                    fecha_aceptacion_infraestructura=s.fecha_aceptacion_infraestructura,
                    fecha_despacho=s.fecha_despacho,
                    fecha_cierre=s.fecha_cierre,
                    horas_ciclo_total=dh_total,
                    cantidad_items=len(detalles),
                    unidades_solicitadas=uds_sol,
                    unidades_despachadas=uds_desp,
                    cumplimiento_pct=cumpl_pct,
                    motivo_justificacion=s.motivo_justificacion,
                )
            )

        avg = lambda lst: round(sum(lst) / len(lst), 2) if lst else None
        tiempos_sla = SolicitudReporteTiemposSLA(
            promedio_horas_aprobacion_director=avg(h_aprob),
            promedio_horas_aceptacion_infra=avg(h_acept),
            promedio_horas_despacho=avg(h_desp),
            promedio_horas_cierre_entrega=avg(h_cierre),
            promedio_horas_ciclo_total=avg(h_total),
            muestras_ciclo_completo=len(h_total),
        )

        tasa_cumplimiento_pct = (
            round((total_uds_despachadas / total_uds_solicitadas) * 100, 2)
            if total_uds_solicitadas > 0
            else 0.0
        )

        base_sol = total_uds_solicitadas or 1
        base_desp = total_uds_despachadas or 1

        por_estado = [
            DistribucionGrupoItem(
                clave=k,
                etiqueta=k,
                cantidad_registros=v["regs"],
                total_unidades=v["sol"],
                unidades_despachadas=v["desp"],
                porcentaje_unidades=round((v["sol"] / base_sol) * 100, 2) if total_uds_solicitadas > 0 else 0.0,
            )
            for k, v in sorted(estado_agg.items(), key=lambda x: x[1]["regs"], reverse=True)
        ]

        por_departamento = [
            DistribucionGrupoItem(
                clave=k,
                etiqueta=k,
                cantidad_registros=v["regs"],
                total_unidades=v["sol"],
                unidades_despachadas=v["desp"],
                porcentaje_unidades=round((v["sol"] / base_sol) * 100, 2) if total_uds_solicitadas > 0 else 0.0,
            )
            for k, v in sorted(depto_agg.items(), key=lambda x: x[1]["sol"], reverse=True)
        ]

        por_almacen_despacho = [
            DistribucionGrupoItem(
                clave=v["clave"],
                etiqueta=v["etiqueta"],
                sub_etiqueta=v["sub_etiqueta"],
                cantidad_registros=v["regs"],
                total_unidades=v["uds"],
                porcentaje_unidades=round((v["uds"] / base_desp) * 100, 2) if total_uds_despachadas > 0 else 0.0,
            )
            for v in sorted(almacen_agg.values(), key=lambda x: x["uds"], reverse=True)
        ]

        serie_mensual = [
            SerieMensualItem(
                periodo=p,
                cantidad_registros=vals["regs"],
                total_unidades=vals["sol"],
                registros_secundarios=vals["cerradas"],
                unidades_secundarias=vals["desp"],
            )
            for p, vals in sorted(mensual_agg.items(), key=lambda x: x[0])
        ]

        top_productos = [
            TopProductoReporteItem(**p)
            for p in sorted(prod_agg.values(), key=lambda x: x["cantidad_total"], reverse=True)[:15]
        ]

        return SolicitudReporteResponse(
            filtros=ReporteFiltrosAplicados(
                fecha_inicio=fecha_inicio,
                fecha_fin=fecha_fin,
                estado=estado,
                id_departamento=id_departamento,
                id_almacen=id_almacen,
                search=search,
                generado_en=datetime.now(timezone.utc),
                generado_por=_get_user_display(current_user),
            ),
            resumen=SolicitudReporteResumen(
                total_solicitudes=total_solicitudes,
                total_abiertas=total_abiertas,
                total_pendientes_director=total_pendientes_director,
                total_en_proceso=total_en_proceso,
                total_entrega_en_camino=total_entrega_en_camino,
                total_cerradas=total_cerradas,
                tasa_cierre_pct=tasa_cierre_pct,
                total_unidades_solicitadas=total_uds_solicitadas,
                total_unidades_despachadas=total_uds_despachadas,
                tasa_cumplimiento_pct=tasa_cumplimiento_pct,
                departamentos_solicitantes=len(deptos_unicos),
                productos_distintos=len(productos_unicos),
                tiempos_sla=tiempos_sla,
            ),
            por_estado=por_estado,
            por_departamento=por_departamento,
            por_almacen_despacho=por_almacen_despacho,
            serie_mensual=serie_mensual,
            top_productos=top_productos,
            registros=filas,
        )

    def exportar_solicitudes(
        self,
        db: Session,
        current_user: Usuarios,
        formato: str = "xlsx",
        fecha_inicio: Optional[str] = None,
        fecha_fin: Optional[str] = None,
        estado: Optional[str] = None,
        id_departamento: Optional[int] = None,
        id_almacen: Optional[int] = None,
        search: Optional[str] = None,
    ) -> Tuple[bytes, str, str]:
        """Retorna (contenido_bytes, media_type, filename)."""
        fmt = (formato or "xlsx").strip().lower()
        if fmt not in {"xlsx", "csv", "json", "pdf"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Formato de exportación no soportado. Use: xlsx, csv, json o pdf.",
            )

        reporte = self.generar_reporte_solicitudes(
            db=db,
            current_user=current_user,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            estado=estado,
            id_departamento=id_departamento,
            id_almacen=id_almacen,
            search=search,
        )
        solicitudes = self._query_solicitudes(
            db=db,
            current_user=current_user,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            estado=estado,
            id_departamento=id_departamento,
            id_almacen=id_almacen,
            search=search,
        )

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")
        base_name = f"reporte_solicitudes_{timestamp}"

        if fmt == "pdf":
            pdf_bytes = self._build_solicitudes_pdf(reporte, solicitudes)
            return pdf_bytes, "application/pdf", f"{base_name}.pdf"

        if fmt == "json":
            detalle_plano = self._build_solicitudes_detalle_rows(solicitudes)
            payload = reporte.model_dump(mode="json")
            payload["detalle_despacho_plano"] = [
                dict(zip(self._SOLICITUD_DETALLE_HEADERS, row)) for row in detalle_plano
            ]
            content = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
            return content, "application/json; charset=utf-8", f"{base_name}.json"

        detalle_rows = self._build_solicitudes_detalle_rows(solicitudes)

        if fmt == "csv":
            content = build_csv_bytes(self._SOLICITUD_DETALLE_HEADERS, detalle_rows)
            return content, "text/csv; charset=utf-8", f"{base_name}.csv"

        # XLSX Multi-hoja
        res = reporte.resumen
        sla = res.tiempos_sla
        resumen_rows: List[List[Any]] = [
            ["Generado en (UTC)", _fmt_dt(reporte.filtros.generado_en)],
            ["Generado por", reporte.filtros.generado_por],
            ["Filtro Fecha Inicio", fecha_inicio or "Todo el histórico"],
            ["Filtro Fecha Fin", fecha_fin or "Actualidad"],
            ["Filtro Estado", estado or "ALL"],
            ["", ""],
            ["Total Solicitudes", res.total_solicitudes],
            ["Abiertas (Total)", res.total_abiertas],
            ["Abiertas (Pendientes Aprobación Director)", res.total_pendientes_director],
            ["En Proceso", res.total_en_proceso],
            ["Entrega en Camino", res.total_entrega_en_camino],
            ["Cerradas", res.total_cerradas],
            ["Tasa de Cierre (%)", res.tasa_cierre_pct],
            ["Total Unidades Solicitadas", res.total_unidades_solicitadas],
            ["Total Unidades Despachadas", res.total_unidades_despachadas],
            ["Tasa de Cumplimiento (%)", res.tasa_cumplimiento_pct],
            ["Departamentos Solicitantes Activos", res.departamentos_solicitantes],
            ["Productos Distintos Solicitados", res.productos_distintos],
            ["", ""],
            ["--- TIEMPOS PROMEDIO DE CICLO (SLA EN HORAS) ---", "Horas Promedio"],
            ["Creación -> Aprobación Director", sla.promedio_horas_aprobacion_director if sla.promedio_horas_aprobacion_director is not None else "N/D"],
            ["Aprobación -> Aceptación Infraestructura", sla.promedio_horas_aceptacion_infra if sla.promedio_horas_aceptacion_infra is not None else "N/D"],
            ["Aceptación -> Despacho Físico", sla.promedio_horas_despacho if sla.promedio_horas_despacho is not None else "N/D"],
            ["Despacho -> Cierre / Conformidad", sla.promedio_horas_cierre_entrega if sla.promedio_horas_cierre_entrega is not None else "N/D"],
            [f"Ciclo Total (Creación -> Cierre, n={sla.muestras_ciclo_completo})", sla.promedio_horas_ciclo_total if sla.promedio_horas_ciclo_total is not None else "N/D"],
        ]
        if reporte.por_departamento:
            resumen_rows.append(["", ""])
            resumen_rows.append(["--- DEMANDA POR DEPARTAMENTO ---", "Unidades Solicitadas"])
            for d in reporte.por_departamento:
                resumen_rows.append([f"{d.etiqueta} ({d.cantidad_registros} solicitudes)", d.total_unidades])
        if reporte.serie_mensual:
            resumen_rows.append(["", ""])
            resumen_rows.append(["--- SERIE TEMPORAL MENSUAL (YYYY-MM) ---", "Unidades Solicitadas"])
            for m in reporte.serie_mensual:
                resumen_rows.append([f"{m.periodo} ({m.cantidad_registros} solicitudes)", m.total_unidades])

        trazabilidad_headers = [
            "ID",
            "Nº Solicitud",
            "Fecha Solicitud",
            "Departamento Solicitante",
            "Solicitante",
            "Cargo",
            "Estado Actual",
            "Aprobada por Director",
            "Director Aprueba",
            "Fecha Aprob. Director",
            "Director Infraestructura",
            "Fecha Acept. Infraestructura",
            "Responsable Despacho",
            "Fecha Despacho",
            "Receptor Conformidad",
            "Fecha Cierre",
            "Ciclo Total (Horas)",
            "Cant. Ítems",
            "Uds. Solicitadas",
            "Uds. Despachadas",
            "Cumplimiento (%)",
            "Motivo / Justificación",
        ]
        trazabilidad_rows = [
            [
                f.id,
                f.numero_solicitud,
                _fmt_dt(f.fecha_solicitud),
                f.departamento_solicitante,
                f.solicitante,
                f.cargo_solicitante,
                f.estado,
                f.aprobada_por_director,
                f.director_aprueba or "",
                _fmt_dt(f.fecha_aprobacion_director),
                f.director_infraestructura or "",
                _fmt_dt(f.fecha_aceptacion_infraestructura),
                f.usuario_despacha or "",
                _fmt_dt(f.fecha_despacho),
                f.usuario_recibe or "",
                _fmt_dt(f.fecha_cierre),
                f.horas_ciclo_total if f.horas_ciclo_total is not None else "",
                f.cantidad_items,
                f.unidades_solicitadas,
                f.unidades_despachadas,
                f.cumplimiento_pct,
                f.motivo_justificacion or "",
            ]
            for f in reporte.registros
        ]

        sheets = [
            ExcelSheet(
                name="Resumen_Ejecutivo",
                title="Reporte Analítico de Solicitudes, Despacho y Tiempos de Ciclo",
                subtitle=f"Período: {fecha_inicio or 'Inicio'} a {fecha_fin or 'Hoy'} | Generado por {reporte.filtros.generado_por}",
                headers=["Indicador / Dimensión", "Valor"],
                rows=resumen_rows,
            ),
            ExcelSheet(
                name="Solicitudes_Trazabilidad",
                title="Trazabilidad Completa y Tiempos SLA por Solicitud",
                headers=trazabilidad_headers,
                rows=trazabilidad_rows,
            ),
            ExcelSheet(
                name="Detalle_Despacho",
                title="Dataset Normalizado de Insumos Solicitados y Despachados (Para Estudios)",
                headers=self._SOLICITUD_DETALLE_HEADERS,
                rows=detalle_rows,
            ),
        ]

        return (
            build_xlsx_bytes(sheets),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"{base_name}.xlsx",
        )

    _SOLICITUD_DETALLE_HEADERS = [
        "ID_Solicitud",
        "Numero_Solicitud",
        "Fecha_Solicitud",
        "Anio_Mes",
        "Estado_Solicitud",
        "Departamento_Solicitante",
        "Solicitante",
        "Cargo_Solicitante",
        "SKU_Producto",
        "Nombre_Producto",
        "Categoria",
        "Unidad_Medida",
        "Cantidad_Solicitada",
        "Cantidad_Despachada",
        "Cumplimiento_Item_Pct",
        "Estado_Item",
        "Almacen_Despacho",
        "Tipo_Almacen",
        "Horas_Ciclo_Total",
        "Observaciones_Item",
    ]

    def _build_solicitudes_detalle_rows(self, solicitudes: List[Solicitudes]) -> List[List[Any]]:
        rows: List[List[Any]] = []
        for s in solicitudes:
            depto_nombre = (
                s.departamento_solicitante.nombre
                if s.departamento_solicitante
                else (
                    s.empleado_solicita.departamento.nombre
                    if s.empleado_solicita and s.empleado_solicita.departamento
                    else "Sin Departamento"
                )
            )
            solicitante_nombre = (
                f"{s.empleado_solicita.nombre} {s.empleado_solicita.apellido}"
                if s.empleado_solicita
                else f"Empleado #{s.id_empleado_solicita}"
            )
            cargo = s.empleado_solicita.cargo if s.empleado_solicita else ""
            anio_mes = s.fecha_solicitud.strftime("%Y-%m") if s.fecha_solicitud else ""
            fecha_str = _fmt_dt(s.fecha_solicitud)
            horas_total = _diff_hours(s.fecha_solicitud, s.fecha_cierre)

            for d in s.detalles or []:
                prod = d.producto
                alm = d.almacen_despacho
                c_sol = d.cantidad_solicitada or 0
                c_desp = d.cantidad_despachada or 0
                cumpl_item = round((c_desp / c_sol) * 100, 2) if c_sol > 0 else 0.0
                rows.append(
                    [
                        s.id,
                        s.numero_solicitud,
                        fecha_str,
                        anio_mes,
                        s.estado,
                        depto_nombre,
                        solicitante_nombre,
                        cargo,
                        prod.codigo if prod else f"SKU-{d.id_producto}",
                        prod.nombre if prod else f"Producto #{d.id_producto}",
                        prod.categoria.nombre if prod and prod.categoria else "Sin Categoría",
                        prod.unidad_medida if prod else "UNIDAD",
                        c_sol,
                        c_desp,
                        cumpl_item,
                        d.estado_item or "PENDIENTE",
                        alm.nombre if alm else "Pendiente de asignar",
                        alm.tipo if alm else "",
                        horas_total if horas_total is not None else "",
                        d.observaciones_item or "",
                    ]
                )
        return rows

    @staticmethod
    def _fmt_hours_pdf(hours: Optional[float]) -> str:
        if hours is None:
            return "N/D"
        if hours < 1:
            return f"{round(hours * 60)} min"
        if hours >= 24:
            return f"{hours:.1f} h ({hours / 24:.1f} d)"
        return f"{hours:.1f} h"

    def _build_recepciones_pdf(
        self,
        reporte: RecepcionReporteResponse,
        recepciones: List[Recepciones],
    ) -> bytes:
        res = reporte.resumen
        flt = reporte.filtros
        pdf = PDFReportBuilder(
            title="Reporte Analítico de Entradas y Recepciones",
            subtitle="Sistema de Gestión de Inventarios y Trazabilidad - Estudio Histórico",
            meta_lines=[
                f"Generado: {_fmt_dt(flt.generado_en)} UTC",
                f"Usuario: {flt.generado_por}",
            ],
            accent_rgb=(0.04, 0.45, 0.35),
        )
        pdf.add_filters_box(
            f"Parámetros aplicados: Período desde [{flt.fecha_inicio or 'Inicio histórico'}] hasta [{flt.fecha_fin or 'Actualidad'}]  |  "
            f"Estado: [{flt.estado or 'Todos'}]  |  Almacén ID: [{flt.id_almacen or 'Todos'}]"
        )
        pdf.add_kpi_cards([
            PdfKpiCard(
                label="Total Recepciones",
                value=str(res.total_recepciones),
                subtext=f"Completadas: {res.total_completadas} | Anuladas: {res.total_anuladas} ({res.tasa_anulacion_pct}%)",
            ),
            PdfKpiCard(
                label="Unidades Ingresadas",
                value=f"{res.total_unidades_recibidas:,}".replace(",", "."),
                subtext=f"Promedio: {res.promedio_unidades_por_recepcion} uds/recepción",
            ),
            PdfKpiCard(
                label="Catálogo Cubierto",
                value=f"{res.productos_distintos} prod.",
                subtext=f"{res.total_lineas_producto} líneas de detalle",
            ),
            PdfKpiCard(
                label="Almacenes Activos",
                value=str(res.almacenes_activos),
                subtext=f"Unidades anuladas: {res.total_unidades_anuladas}",
            ),
        ])

        pdf.add_section_title("1. Distribución de Ingresos por Almacén Destino")
        pdf.add_table(
            headers=["Almacén", "Tipo", "Recepciones", "Unidades", "% Participación"],
            rows=[
                [g.etiqueta, g.sub_etiqueta or "GENERAL", g.cantidad_registros, g.total_unidades, f"{g.porcentaje_unidades}%"]
                for g in reporte.por_almacen
            ],
            col_ratios=[3.2, 1.4, 1.0, 1.1, 1.2],
            alignments=["L", "L", "R", "R", "R"],
        )

        pdf.add_section_title("2. Calidad e Inspección de Insumos y Evolución Mensual")
        pdf.add_table(
            headers=["Estado del Producto", "Líneas Evaluadas", "Unidades", "% del Total"],
            rows=[
                [c.etiqueta, c.cantidad_registros, c.total_unidades, f"{c.porcentaje_unidades}%"]
                for c in reporte.por_estado_producto
            ],
            col_ratios=[2.8, 1.3, 1.3, 1.2],
            alignments=["L", "R", "R", "R"],
        )

        if reporte.serie_mensual:
            pdf.add_table(
                headers=["Período (Año-Mes)", "Recepciones", "Unidades Válidas", "Anuladas", "Uds. Anuladas"],
                rows=[
                    [s.periodo, s.cantidad_registros, s.total_unidades, s.registros_secundarios, s.unidades_secundarias]
                    for s in reporte.serie_mensual
                ],
                col_ratios=[1.8, 1.2, 1.5, 1.1, 1.2],
                alignments=["L", "R", "R", "R", "R"],
            )

        pdf.add_section_title("3. Top Productos con Mayor Volumen de Ingreso")
        pdf.add_table(
            headers=["SKU", "Producto", "Categoría", "Recepciones", "Cantidad Total", "Unidad", "No Conforme"],
            rows=[
                [p.codigo, p.nombre, p.categoria, p.frecuencia_registros, p.cantidad_total, p.unidad_medida, p.cantidad_secundaria]
                for p in reporte.top_productos
            ],
            col_ratios=[1.3, 2.8, 1.6, 1.0, 1.1, 0.9, 1.0],
            alignments=["L", "L", "L", "R", "R", "L", "R"],
        )

        pdf.add_section_title(f"4. Registro Detallado de Recepciones ({len(reporte.registros)} registros)")
        pdf.add_table(
            headers=["Nº Recepción", "Fecha", "Almacén", "Receptor", "Estado", "Ítems", "Unidades", "Observaciones"],
            rows=[
                [
                    r.numero_recepcion,
                    _fmt_dt(r.fecha_recepcion)[:16],
                    f"{r.almacen_nombre} ({r.almacen_tipo})",
                    r.empleado_receptor,
                    r.estado,
                    r.cantidad_items,
                    r.total_unidades,
                    r.observaciones or "-",
                ]
                for r in reporte.registros
            ],
            col_ratios=[1.3, 1.3, 2.0, 1.6, 1.0, 0.6, 0.8, 2.2],
            alignments=["L", "L", "L", "L", "C", "R", "R", "L"],
            font_size=7.4,
        )

        detalle_rows = self._build_recepciones_detalle_rows(recepciones)
        pdf.add_section_title(f"5. Desglose por Producto Ingresado ({len(detalle_rows)} líneas)")
        pdf.add_table(
            headers=["Nº Recepción", "Fecha", "Almacén", "SKU", "Producto", "Cantidad", "Estado Ítem"],
            rows=[
                [row[1], str(row[2])[:16], row[5], row[9], row[10], f"{row[13]} {row[12]}", row[14]]
                for row in detalle_rows
            ],
            col_ratios=[1.3, 1.3, 1.8, 1.1, 2.6, 1.1, 1.1],
            alignments=["L", "L", "L", "L", "L", "R", "C"],
            font_size=7.3,
        )
        return pdf.build()

    def _build_solicitudes_pdf(
        self,
        reporte: SolicitudReporteResponse,
        solicitudes: List[Solicitudes],
    ) -> bytes:
        res = reporte.resumen
        sla = res.tiempos_sla
        flt = reporte.filtros
        pdf = PDFReportBuilder(
            title="Reporte Analítico de Solicitudes, Despacho y SLA",
            subtitle="Sistema de Gestión de Inventarios y Trazabilidad - Estudio Operativo",
            meta_lines=[
                f"Generado: {_fmt_dt(flt.generado_en)} UTC",
                f"Usuario: {flt.generado_por}",
            ],
            accent_rgb=(0.12, 0.25, 0.58),
        )
        pdf.add_filters_box(
            f"Parámetros aplicados: Período desde [{flt.fecha_inicio or 'Inicio histórico'}] hasta [{flt.fecha_fin or 'Actualidad'}]  |  "
            f"Estado: [{flt.estado or 'Todos'}]  |  Dpto. ID: [{flt.id_departamento or 'Todos'}]  |  Almacén ID: [{flt.id_almacen or 'Todos'}]"
        )
        pdf.add_kpi_cards([
            PdfKpiCard(
                label="Total Solicitudes",
                value=str(res.total_solicitudes),
                subtext=f"Cerradas: {res.total_cerradas} ({res.tasa_cierre_pct}%) | En curso: {res.total_en_proceso + res.total_entrega_en_camino}",
            ),
            PdfKpiCard(
                label="Cumplimiento Entrega",
                value=f"{res.tasa_cumplimiento_pct}%",
                subtext=f"{res.total_unidades_despachadas} despachadas / {res.total_unidades_solicitadas} solicitadas",
            ),
            PdfKpiCard(
                label="Ciclo Promedio Total",
                value=self._fmt_hours_pdf(sla.promedio_horas_ciclo_total),
                subtext=f"Muestra: {sla.muestras_ciclo_completo} casos cerrados",
            ),
            PdfKpiCard(
                label="Cobertura y Catálogo",
                value=f"{res.departamentos_solicitantes} dptos.",
                subtext=f"{res.productos_distintos} productos distintos",
            ),
        ])

        pdf.add_section_title("1. Eficiencia Operativa: Tiempos Promedio entre Etapas (SLA)")
        pdf.add_table(
            headers=[
                "Creación -> Aprob. Director",
                "Aprobación -> Acept. Infraestructura",
                "Aceptación -> Despacho Físico",
                "Despacho -> Cierre / Conformidad",
                "Ciclo Total Completo",
            ],
            rows=[
                [
                    self._fmt_hours_pdf(sla.promedio_horas_aprobacion_director),
                    self._fmt_hours_pdf(sla.promedio_horas_aceptacion_infra),
                    self._fmt_hours_pdf(sla.promedio_horas_despacho),
                    self._fmt_hours_pdf(sla.promedio_horas_cierre_entrega),
                    self._fmt_hours_pdf(sla.promedio_horas_ciclo_total),
                ]
            ],
            col_ratios=[1.0, 1.1, 1.0, 1.0, 1.0],
            alignments=["C", "C", "C", "C", "C"],
        )

        pdf.add_section_title("2. Demanda por Departamento Solicitante y Salidas por Almacén")
        pdf.add_table(
            headers=["Departamento Solicitante", "Solicitudes", "Uds. Solicitadas", "Uds. Despachadas", "% Demanda"],
            rows=[
                [d.etiqueta, d.cantidad_registros, d.total_unidades, d.unidades_despachadas or 0, f"{d.porcentaje_unidades}%"]
                for d in reporte.por_departamento
            ],
            col_ratios=[3.0, 1.0, 1.2, 1.2, 1.1],
            alignments=["L", "R", "R", "R", "R"],
        )

        if reporte.por_almacen_despacho:
            pdf.add_table(
                headers=["Almacén de Despacho", "Tipo", "Despachos", "Uds. Despachadas", "% Salidas"],
                rows=[
                    [a.etiqueta, a.sub_etiqueta or "GENERAL", a.cantidad_registros, a.total_unidades, f"{a.porcentaje_unidades}%"]
                    for a in reporte.por_almacen_despacho
                ],
                col_ratios=[3.0, 1.3, 1.0, 1.2, 1.1],
                alignments=["L", "L", "R", "R", "R"],
            )

        pdf.add_section_title("3. Top Productos con Mayor Demanda")
        pdf.add_table(
            headers=["SKU", "Producto", "Categoría", "Frecuencia", "Solicitadas", "Despachadas", "Unidad"],
            rows=[
                [p.codigo, p.nombre, p.categoria, p.frecuencia_registros, p.cantidad_total, p.cantidad_secundaria, p.unidad_medida]
                for p in reporte.top_productos
            ],
            col_ratios=[1.3, 2.8, 1.6, 1.0, 1.1, 1.1, 0.9],
            alignments=["L", "L", "L", "R", "R", "R", "L"],
        )

        pdf.add_section_title(f"4. Trazabilidad Consolidada de Solicitudes ({len(reporte.registros)} registros)")
        pdf.add_table(
            headers=["Nº Solicitud", "Fecha", "Departamento", "Solicitante", "Estado", "Sol / Desp", "Cumpl.", "Ciclo Total"],
            rows=[
                [
                    r.numero_solicitud,
                    _fmt_dt(r.fecha_solicitud)[:16],
                    r.departamento_solicitante,
                    r.solicitante,
                    r.estado,
                    f"{r.unidades_solicitadas} / {r.unidades_despachadas}",
                    f"{r.cumplimiento_pct}%",
                    self._fmt_hours_pdf(r.horas_ciclo_total),
                ]
                for r in reporte.registros
            ],
            col_ratios=[1.3, 1.3, 2.0, 1.7, 1.2, 1.0, 0.8, 1.0],
            alignments=["L", "L", "L", "L", "C", "R", "R", "R"],
            font_size=7.4,
        )

        detalle_rows = self._build_solicitudes_detalle_rows(solicitudes)
        pdf.add_section_title(f"5. Desglose de Ítems Solicitados y Despachados ({len(detalle_rows)} líneas)")
        pdf.add_table(
            headers=["Nº Solicitud", "Departamento", "SKU", "Producto", "Sol.", "Desp.", "Cumpl.", "Almacén Despacho"],
            rows=[
                [row[1], row[5], row[8], row[9], row[12], row[13], f"{row[14]}%", row[16]]
                for row in detalle_rows
            ],
            col_ratios=[1.2, 1.6, 1.0, 2.5, 0.6, 0.6, 0.8, 1.9],
            alignments=["L", "L", "L", "L", "R", "R", "R", "L"],
            font_size=7.2,
        )
        return pdf.build()


reporte_service = ReporteService()
