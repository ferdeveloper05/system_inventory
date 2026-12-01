import React, { useState, useMemo, useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import { recepcionesApi } from '../api/recepcionesApi';
import { AlmacenRef, RecepcionReporteParams } from '../types';
import {
  FormatoExportacion,
  escapeHtml,
  openPrintableReportWindow,
} from '../../../utils/reportExport';
import {
  X,
  BarChart3,
  FileSpreadsheet,
  FileText,
  FileCode2,
  Printer,
  Calendar,
  RefreshCw,
  CheckCircle2,
  XCircle,
  Boxes,
  Warehouse,
  TrendingUp,
  AlertCircle,
  Loader2,
  ShieldAlert,
} from 'lucide-react';

interface ReporteRecepcionesModalProps {
  isOpen: boolean;
  onClose: () => void;
  almacenes: AlmacenRef[];
  initialAlmacen?: string;
  initialEstado?: string;
}

const formatDateInput = (d: Date): string => {
  const yyyy = d.getFullYear();
  const mm = String(d.getMonth() + 1).padStart(2, '0');
  const dd = String(d.getDate()).padStart(2, '0');
  return `${yyyy}-${mm}-${dd}`;
};

export const ReporteRecepcionesModal: React.FC<ReporteRecepcionesModalProps> = ({
  isOpen,
  onClose,
  almacenes,
  initialAlmacen = 'ALL',
  initialEstado = 'ALL',
}) => {
  const [fechaInicio, setFechaInicio] = useState<string>('');
  const [fechaFin, setFechaFin] = useState<string>('');
  const [selectedAlmacen, setSelectedAlmacen] = useState<string>(initialAlmacen);
  const [selectedEstado, setSelectedEstado] = useState<string>(initialEstado);
  const [exportingFormat, setExportingFormat] = useState<FormatoExportacion | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      setSelectedAlmacen(initialAlmacen);
      setSelectedEstado(initialEstado);
      setExportError(null);
    }
  }, [isOpen, initialAlmacen, initialEstado]);

  const queryParams: RecepcionReporteParams = useMemo(
    () => ({
      fecha_inicio: fechaInicio || undefined,
      fecha_fin: fechaFin || undefined,
      id_almacen: selectedAlmacen === 'ALL' ? undefined : Number(selectedAlmacen),
      estado: selectedEstado === 'ALL' ? undefined : selectedEstado,
    }),
    [fechaInicio, fechaFin, selectedAlmacen, selectedEstado]
  );

  const {
    data: reporte,
    isLoading,
    isFetching,
    error,
    refetch,
  } = useQuery({
    queryKey: ['recepciones-reporte', queryParams],
    queryFn: () => recepcionesApi.getReporte(queryParams),
    enabled: isOpen,
  });

  if (!isOpen) return null;

  const applyPreset = (preset: '7d' | '30d' | 'month' | 'quarter' | 'all') => {
    const today = new Date();
    if (preset === 'all') {
      setFechaInicio('');
      setFechaFin('');
      return;
    }
    const endStr = formatDateInput(today);
    const start = new Date(today);
    if (preset === '7d') start.setDate(today.getDate() - 7);
    else if (preset === '30d') start.setDate(today.getDate() - 30);
    else if (preset === 'month') start.setDate(1);
    else if (preset === 'quarter') start.setMonth(today.getMonth() - 3);
    setFechaInicio(formatDateInput(start));
    setFechaFin(endStr);
  };

  const handleExport = async (formato: FormatoExportacion) => {
    setExportError(null);
    setExportingFormat(formato);
    try {
      await recepcionesApi.exportarReporte(formato, queryParams);
    } catch (err: any) {
      setExportError(
        err.response?.data?.detail ||
          `Error al exportar el reporte en formato ${formato.toUpperCase()}.`
      );
    } finally {
      setExportingFormat(null);
    }
  };

  const handlePrintPdf = () => {
    if (!reporte) return;
    const { resumen, filtros, por_almacen, por_estado_producto, top_productos, registros } =
      reporte;

    const almHtml = por_almacen
      .map(
        (a) => `
      <tr>
        <td>${escapeHtml(a.etiqueta)}</td>
        <td>${escapeHtml(a.sub_etiqueta || 'GENERAL')}</td>
        <td class="num">${a.cantidad_registros}</td>
        <td class="num">${a.total_unidades.toLocaleString('es-ES')}</td>
        <td class="num">${a.porcentaje_unidades}%</td>
      </tr>`
      )
      .join('');

    const calidadHtml = por_estado_producto
      .map(
        (c) => `
      <tr>
        <td>${escapeHtml(c.etiqueta)}</td>
        <td class="num">${c.cantidad_registros}</td>
        <td class="num">${c.total_unidades.toLocaleString('es-ES')}</td>
        <td class="num">${c.porcentaje_unidades}%</td>
      </tr>`
      )
      .join('');

    const topProdHtml = top_productos
      .map(
        (p, idx) => `
      <tr>
        <td class="num">${idx + 1}</td>
        <td>${escapeHtml(p.codigo)}</td>
        <td>${escapeHtml(p.nombre)}</td>
        <td>${escapeHtml(p.categoria)}</td>
        <td class="num">${p.frecuencia_registros}</td>
        <td class="num"><strong>${p.cantidad_total.toLocaleString('es-ES')}</strong> ${escapeHtml(
          p.unidad_medida
        )}</td>
        <td class="num">${p.cantidad_secundaria}</td>
      </tr>`
      )
      .join('');

    const rowsHtml = registros
      .slice(0, 150)
      .map(
        (r) => `
      <tr>
        <td><strong>${escapeHtml(r.numero_recepcion)}</strong></td>
        <td>${escapeHtml(new Date(r.fecha_recepcion).toLocaleString('es-ES'))}</td>
        <td>${escapeHtml(r.almacen_nombre)} (${escapeHtml(r.almacen_tipo)})</td>
        <td>${escapeHtml(r.empleado_receptor)}</td>
        <td><span class="badge">${escapeHtml(r.estado)}</span></td>
        <td class="num">${r.cantidad_items}</td>
        <td class="num">${r.total_unidades}</td>
        <td class="num">${r.items_conforme} / ${r.items_observados} obs.</td>
      </tr>`
      )
      .join('');

    const bodyHtml = `
      <div class="report-header">
        <div>
          <h1>Reporte Analítico de Entradas y Recepciones</h1>
          <div>Sistema de Gestión de Inventarios y Trazabilidad</div>
        </div>
        <div class="meta">
          <div><strong>Generado:</strong> ${escapeHtml(
            new Date(filtros.generado_en).toLocaleString('es-ES')
          )}</div>
          <div><strong>Usuario:</strong> ${escapeHtml(filtros.generado_por)}</div>
        </div>
      </div>

      <div class="filters-box">
        <strong>Parámetros del Estudio:</strong>
        Período: <strong>${escapeHtml(filtros.fecha_inicio || 'Inicio histórico')}</strong> al <strong>${escapeHtml(
      filtros.fecha_fin || 'Actualidad'
    )}</strong> |
        Estado: <strong>${escapeHtml(filtros.estado || 'Todos')}</strong> |
        Almacén ID: <strong>${escapeHtml(filtros.id_almacen ?? 'Todos')}</strong>
      </div>

      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="label">Total Recepciones</div>
          <div class="value">${resumen.total_recepciones}</div>
          <div class="sub">Completadas: ${resumen.total_completadas} | Anuladas: ${resumen.total_anuladas} (${resumen.tasa_anulacion_pct}%)</div>
        </div>
        <div class="kpi-card">
          <div class="label">Unidades Ingresadas</div>
          <div class="value">${resumen.total_unidades_recibidas.toLocaleString('es-ES')}</div>
          <div class="sub">Promedio: ${resumen.promedio_unidades_por_recepcion} uds/recepción</div>
        </div>
        <div class="kpi-card">
          <div class="label">Catálogo Cubierto</div>
          <div class="value">${resumen.productos_distintos} prod.</div>
          <div class="sub">${resumen.total_lineas_producto} líneas de detalle registradas</div>
        </div>
        <div class="kpi-card">
          <div class="label">Almacenes Activos</div>
          <div class="value">${resumen.almacenes_activos}</div>
          <div class="sub">Unidades anuladas: ${resumen.total_unidades_anuladas}</div>
        </div>
      </div>

      <div class="two-col">
        <div>
          <h2>Ingresos por Almacén Destino</h2>
          <table>
            <thead>
              <tr><th>Almacén</th><th>Tipo</th><th class="num">Recep.</th><th class="num">Unidades</th><th class="num">%</th></tr>
            </thead>
            <tbody>${almHtml || '<tr><td colspan="5">Sin datos</td></tr>'}</tbody>
          </table>
        </div>
        <div>
          <h2>Calidad de Mercancía Recibida</h2>
          <table>
            <thead>
              <tr><th>Estado Ítem</th><th class="num">Líneas</th><th class="num">Unidades</th><th class="num">%</th></tr>
            </thead>
            <tbody>${calidadHtml || '<tr><td colspan="4">Sin datos</td></tr>'}</tbody>
          </table>
        </div>
      </div>

      <h2>Top Productos Más Ingresados en el Período</h2>
      <table>
        <thead>
          <tr><th class="num">#</th><th>SKU</th><th>Producto</th><th>Categoría</th><th class="num">Frec.</th><th class="num">Total Ingresado</th><th class="num">No Conforme</th></tr>
        </thead>
        <tbody>${topProdHtml || '<tr><td colspan="7">Sin datos</td></tr>'}</tbody>
      </table>

      <div class="page-break"></div>
      <h2>Detalle Consolidado de Recepciones (${registros.length}${registros.length > 150 ? ' — mostrando primeras 150; use XLSX/CSV para el dataset completo' : ''})</h2>
      <table>
        <thead>
          <tr><th>Nº Recepción</th><th>Fecha</th><th>Almacén</th><th>Receptor</th><th>Estado</th><th class="num">Ítems</th><th class="num">Unidades</th><th class="num">Calidad</th></tr>
        </thead>
        <tbody>${rowsHtml || '<tr><td colspan="8">Sin registros</td></tr>'}</tbody>
      </table>
    `;

    openPrintableReportWindow('Reporte Analítico de Recepciones', bodyHtml);
  };

  const maxMensual = useMemo(() => {
    if (!reporte?.serie_mensual?.length) return 1;
    return Math.max(...reporte.serie_mensual.map((s) => s.total_unidades), 1);
  }, [reporte]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-3 sm:p-5 overflow-y-auto">
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-6xl max-h-[94vh] flex flex-col overflow-hidden border border-slate-200 animate-in fade-in zoom-in-95 duration-150">
        {/* Header */}
        <div className="px-6 py-4 bg-gradient-to-r from-emerald-700 to-teal-700 text-white flex items-center justify-between shrink-0">
          <div className="flex items-center gap-3">
            <div className="p-2.5 bg-white/15 rounded-xl border border-white/20">
              <BarChart3 className="w-6 h-6 text-white" />
            </div>
            <div>
              <h3 className="text-lg font-bold tracking-tight">
                Generación de Reportes y Estudios — Recepciones
              </h3>
              <p className="text-xs text-emerald-100 mt-0.5">
                Analítica histórica de entradas, calidad de insumos y exportación de datasets para estudios futuros.
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-emerald-100 hover:text-white hover:bg-white/15 transition-colors"
            title="Cerrar"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Barra de Filtros del Estudio */}
        <div className="px-6 py-4 bg-slate-50 border-b border-slate-200 space-y-3 shrink-0">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] font-bold uppercase text-slate-500 mr-1">
                Rango rápido:
              </span>
              {[
                { key: '7d', label: 'Últimos 7 días' },
                { key: '30d', label: 'Últimos 30 días' },
                { key: 'month', label: 'Este mes' },
                { key: 'quarter', label: 'Último trimestre' },
                { key: 'all', label: 'Todo el histórico' },
              ].map((p) => (
                <button
                  key={p.key}
                  type="button"
                  onClick={() => applyPreset(p.key as any)}
                  className="px-2.5 py-1 text-xs font-medium rounded-lg bg-white border border-slate-200 text-slate-700 hover:bg-emerald-50 hover:border-emerald-300 hover:text-emerald-800 transition-colors"
                >
                  {p.label}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={() => refetch()}
              disabled={isFetching}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-white border border-slate-300 text-slate-700 hover:bg-slate-100 transition-colors"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isFetching ? 'animate-spin text-emerald-600' : ''}`} />
              Actualizar Vista
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div>
              <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                Fecha Inicio
              </label>
              <div className="relative">
                <Calendar className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
                <input
                  type="date"
                  value={fechaInicio}
                  onChange={(e) => setFechaInicio(e.target.value)}
                  className="w-full pl-8 pr-2.5 py-1.5 text-xs bg-white border border-slate-300 rounded-lg focus:ring-emerald-500 focus:border-emerald-500"
                />
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                Fecha Fin
              </label>
              <div className="relative">
                <Calendar className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
                <input
                  type="date"
                  value={fechaFin}
                  onChange={(e) => setFechaFin(e.target.value)}
                  className="w-full pl-8 pr-2.5 py-1.5 text-xs bg-white border border-slate-300 rounded-lg focus:ring-emerald-500 focus:border-emerald-500"
                />
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                Almacén Destino
              </label>
              <select
                value={selectedAlmacen}
                onChange={(e) => setSelectedAlmacen(e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs bg-white border border-slate-300 rounded-lg focus:ring-emerald-500 focus:border-emerald-500"
              >
                <option value="ALL">Todos los Almacenes</option>
                {almacenes.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.nombre} [{a.tipo}]
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                Estado de Recepción
              </label>
              <select
                value={selectedEstado}
                onChange={(e) => setSelectedEstado(e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs bg-white border border-slate-300 rounded-lg focus:ring-emerald-500 focus:border-emerald-500"
              >
                <option value="ALL">Todos los Estados</option>
                <option value="COMPLETADA">Completadas</option>
                <option value="ANULADA">Anuladas</option>
                <option value="BORRADOR">Borrador</option>
              </select>
            </div>
          </div>
        </div>

        {/* Barra de Descarga / Exportación */}
        <div className="px-6 py-3 bg-white border-b border-slate-200 flex flex-wrap items-center justify-between gap-3 shrink-0">
          <span className="text-xs font-semibold text-slate-600">
            Exportar estudio completo con los filtros actuales:
          </span>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={!!exportingFormat || isLoading}
              onClick={() => handleExport('xlsx')}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-bold rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white shadow-sm disabled:opacity-50 transition-colors"
            >
              {exportingFormat === 'xlsx' ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <FileSpreadsheet className="w-3.5 h-3.5" />
              )}
              <span>Excel Multi-Hoja (.xlsx)</span>
            </button>

            <button
              type="button"
              disabled={!!exportingFormat || isLoading}
              onClick={() => handleExport('csv')}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-bold rounded-lg bg-slate-800 hover:bg-slate-900 text-white shadow-sm disabled:opacity-50 transition-colors"
            >
              {exportingFormat === 'csv' ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <FileText className="w-3.5 h-3.5" />
              )}
              <span>Dataset CSV (.csv)</span>
            </button>

            <button
              type="button"
              disabled={!!exportingFormat || isLoading}
              onClick={() => handleExport('json')}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-bold rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white shadow-sm disabled:opacity-50 transition-colors"
            >
              {exportingFormat === 'json' ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <FileCode2 className="w-3.5 h-3.5" />
              )}
              <span>JSON Analítico (.json)</span>
            </button>

            <button
              type="button"
              disabled={!reporte || isLoading}
              onClick={handlePrintPdf}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-bold rounded-lg bg-white border border-slate-300 hover:bg-slate-100 text-slate-700 disabled:opacity-50 transition-colors"
            >
              <Printer className="w-3.5 h-3.5" />
              <span>Imprimir / PDF</span>
            </button>
          </div>
        </div>

        {/* Contenido Scrollable del Estudio */}
        <div className="p-6 overflow-y-auto space-y-6 bg-slate-50/50 flex-1">
          {exportError && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{exportError}</span>
            </div>
          )}

          {error ? (
            <div className="p-6 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-center gap-3">
              <ShieldAlert className="w-5 h-5 shrink-0" />
              <span>
                {(error as any)?.response?.data?.detail ||
                  'No fue posible cargar la vista analítica del reporte.'}
              </span>
            </div>
          ) : isLoading || !reporte ? (
            <div className="py-16 flex flex-col items-center justify-center text-slate-400">
              <Loader2 className="w-8 h-8 animate-spin text-emerald-600 mb-3" />
              <span className="text-sm font-medium">Procesando datos históricos y métricas...</span>
            </div>
          ) : (
            <>
              {/* Tarjetas KPI del Estudio */}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
                  <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
                    <span>Total Recepciones</span>
                    <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                  </div>
                  <p className="text-2xl font-bold text-slate-900 mt-1">
                    {reporte.resumen.total_recepciones}
                  </p>
                  <p className="text-[11px] text-slate-500 mt-1">
                    <span className="text-emerald-700 font-semibold">
                      {reporte.resumen.total_completadas} completadas
                    </span>{' '}
                    ·{' '}
                    <span className="text-rose-600 font-semibold">
                      {reporte.resumen.total_anuladas} anuladas ({reporte.resumen.tasa_anulacion_pct}%)
                    </span>
                  </p>
                </div>

                <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
                  <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
                    <span>Unidades Ingresadas</span>
                    <Boxes className="w-4 h-4 text-blue-600" />
                  </div>
                  <p className="text-2xl font-bold text-slate-900 mt-1">
                    {reporte.resumen.total_unidades_recibidas.toLocaleString('es-ES')}
                  </p>
                  <p className="text-[11px] text-slate-500 mt-1">
                    Promedio:{' '}
                    <strong className="text-slate-700">
                      {reporte.resumen.promedio_unidades_por_recepcion}
                    </strong>{' '}
                    uds / recepción
                  </p>
                </div>

                <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
                  <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
                    <span>Variedad de Catálogo</span>
                    <TrendingUp className="w-4 h-4 text-indigo-600" />
                  </div>
                  <p className="text-2xl font-bold text-slate-900 mt-1">
                    {reporte.resumen.productos_distintos} prod.
                  </p>
                  <p className="text-[11px] text-slate-500 mt-1">
                    En <strong className="text-slate-700">{reporte.resumen.total_lineas_producto}</strong>{' '}
                    líneas registradas
                  </p>
                </div>

                <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
                  <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
                    <span>Cobertura Almacenes</span>
                    <Warehouse className="w-4 h-4 text-amber-600" />
                  </div>
                  <p className="text-2xl font-bold text-slate-900 mt-1">
                    {reporte.resumen.almacenes_activos}
                  </p>
                  <p className="text-[11px] text-slate-500 mt-1">
                    Unidades anuladas:{' '}
                    <strong className="text-rose-600">
                      {reporte.resumen.total_unidades_anuladas}
                    </strong>
                  </p>
                </div>
              </div>

              {/* Gráficos Analíticos */}
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                {/* Distribución por Almacén */}
                <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
                  <h4 className="text-xs font-bold uppercase text-slate-700 mb-3">
                    Ingresos por Almacén Especializado
                  </h4>
                  {reporte.por_almacen.length === 0 ? (
                    <p className="text-xs text-slate-400 py-6 text-center">Sin ingresos válidos</p>
                  ) : (
                    <div className="space-y-3">
                      {reporte.por_almacen.map((item) => (
                        <div key={item.clave} className="space-y-1">
                          <div className="flex justify-between text-xs">
                            <span className="font-medium text-slate-700 truncate max-w-[180px]" title={item.etiqueta}>
                              {item.etiqueta}
                            </span>
                            <span className="font-bold text-slate-900">
                              {item.total_unidades.toLocaleString('es-ES')} uds ({item.porcentaje_unidades}%)
                            </span>
                          </div>
                          <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                            <div
                              className="h-full bg-emerald-500 rounded-full"
                              style={{ width: `${Math.max(item.porcentaje_unidades, 2)}%` }}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Calidad del Producto */}
                <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
                  <h4 className="text-xs font-bold uppercase text-slate-700 mb-3">
                    Calidad e Inspección de Productos
                  </h4>
                  {reporte.por_estado_producto.length === 0 ? (
                    <p className="text-xs text-slate-400 py-6 text-center">Sin datos de calidad</p>
                  ) : (
                    <div className="space-y-3">
                      {reporte.por_estado_producto.map((item) => {
                        const barColor =
                          item.clave === 'CONFORME'
                            ? 'bg-emerald-500'
                            : item.clave === 'DANADO'
                            ? 'bg-rose-500'
                            : 'bg-amber-500';
                        return (
                          <div key={item.clave} className="space-y-1">
                            <div className="flex justify-between text-xs">
                              <span className="font-semibold text-slate-700">{item.etiqueta}</span>
                              <span className="text-slate-600">
                                <strong>{item.total_unidades}</strong> uds ({item.porcentaje_unidades}%)
                              </span>
                            </div>
                            <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                              <div
                                className={`h-full ${barColor} rounded-full`}
                                style={{ width: `${Math.max(item.porcentaje_unidades, 2)}%` }}
                              />
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>

                {/* Tendencia Mensual */}
                <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
                  <h4 className="text-xs font-bold uppercase text-slate-700 mb-3">
                    Evolución Mensual (Unidades)
                  </h4>
                  {reporte.serie_mensual.length === 0 ? (
                    <p className="text-xs text-slate-400 py-6 text-center">Sin serie histórica</p>
                  ) : (
                    <div className="flex items-end gap-2 h-36 pt-4 overflow-x-auto">
                      {reporte.serie_mensual.map((m) => {
                        const heightPct = Math.round((m.total_unidades / maxMensual) * 100);
                        return (
                          <div
                            key={m.periodo}
                            className="flex-1 min-w-[44px] flex flex-col items-center justify-end h-full group"
                            title={`${m.periodo}: ${m.total_unidades} uds en ${m.cantidad_registros} recepciones`}
                          >
                            <span className="text-[10px] font-bold text-slate-700 mb-1">
                              {m.total_unidades}
                            </span>
                            <div className="w-full max-w-[32px] bg-slate-100 rounded-t-md flex-1 flex items-end overflow-hidden">
                              <div
                                className="w-full bg-teal-500 group-hover:bg-teal-600 transition-all rounded-t-md"
                                style={{ height: `${Math.max(heightPct, 6)}%` }}
                              />
                            </div>
                            <span className="text-[10px] text-slate-500 font-mono mt-1.5">
                              {m.periodo}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              </div>

              {/* Top Productos */}
              <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
                  <h4 className="text-xs font-bold uppercase text-slate-700">
                    Top Productos con Mayor Volumen de Ingreso (Máx. 15)
                  </h4>
                  <span className="text-[11px] text-slate-400">
                    Excluye recepciones anuladas
                  </span>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs text-slate-600">
                    <thead className="bg-slate-50 text-slate-700 font-bold uppercase text-[10px] border-b border-slate-200">
                      <tr>
                        <th className="px-4 py-2.5">SKU</th>
                        <th className="px-4 py-2.5">Producto</th>
                        <th className="px-4 py-2.5">Categoría</th>
                        <th className="px-4 py-2.5 text-center">Recepciones</th>
                        <th className="px-4 py-2.5 text-right">Cantidad Ingresada</th>
                        <th className="px-4 py-2.5 text-right">No Conforme</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {reporte.top_productos.length === 0 ? (
                        <tr>
                          <td colSpan={6} className="text-center py-6 text-slate-400">
                            No hay productos ingresados en el rango seleccionado.
                          </td>
                        </tr>
                      ) : (
                        reporte.top_productos.map((p) => (
                          <tr key={p.id_producto} className="hover:bg-slate-50">
                            <td className="px-4 py-2 font-mono font-semibold text-slate-800">
                              {p.codigo}
                            </td>
                            <td className="px-4 py-2 font-medium text-slate-800">{p.nombre}</td>
                            <td className="px-4 py-2 text-slate-500">{p.categoria}</td>
                            <td className="px-4 py-2 text-center">{p.frecuencia_registros}</td>
                            <td className="px-4 py-2 text-right font-bold text-emerald-700">
                              {p.cantidad_total.toLocaleString('es-ES')} {p.unidad_medida}
                            </td>
                            <td className="px-4 py-2 text-right">
                              {p.cantidad_secundaria > 0 ? (
                                <span className="text-rose-600 font-semibold">
                                  {p.cantidad_secundaria}
                                </span>
                              ) : (
                                <span className="text-slate-400">0</span>
                              )}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Muestra de Registros */}
              <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
                  <h4 className="text-xs font-bold uppercase text-slate-700">
                    Vista Previa de Recepciones ({reporte.registros.length} registros en el estudio)
                  </h4>
                  <span className="text-[11px] text-slate-400">
                    Para el dataset desagregado por producto use Excel o CSV
                  </span>
                </div>
                <div className="overflow-x-auto max-h-64">
                  <table className="w-full text-left text-xs text-slate-600">
                    <thead className="bg-slate-50 text-slate-700 font-bold uppercase text-[10px] border-b border-slate-200 sticky top-0">
                      <tr>
                        <th className="px-4 py-2">Nº Recepción</th>
                        <th className="px-4 py-2">Fecha</th>
                        <th className="px-4 py-2">Almacén</th>
                        <th className="px-4 py-2">Receptor</th>
                        <th className="px-4 py-2">Estado</th>
                        <th className="px-4 py-2 text-right">Unidades</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {reporte.registros.slice(0, 50).map((r) => (
                        <tr key={r.id} className="hover:bg-slate-50">
                          <td className="px-4 py-2 font-mono font-semibold text-slate-800">
                            {r.numero_recepcion}
                          </td>
                          <td className="px-4 py-2 whitespace-nowrap">
                            {new Date(r.fecha_recepcion).toLocaleDateString('es-ES')}
                          </td>
                          <td className="px-4 py-2">{r.almacen_nombre}</td>
                          <td className="px-4 py-2">{r.empleado_receptor}</td>
                          <td className="px-4 py-2">
                            <span
                              className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                r.estado === 'COMPLETADA'
                                  ? 'bg-emerald-100 text-emerald-800'
                                  : r.estado === 'ANULADA'
                                  ? 'bg-rose-100 text-rose-800'
                                  : 'bg-amber-100 text-amber-800'
                              }`}
                            >
                              {r.estado === 'ANULADA' && <XCircle className="w-2.5 h-2.5" />}
                              {r.estado}
                            </span>
                          </td>
                          <td className="px-4 py-2 text-right font-bold">{r.total_unidades}</td>
                        </tr>
                      ))}
                      {reporte.registros.length === 0 && (
                        <tr>
                          <td colSpan={6} className="text-center py-6 text-slate-400">
                            No existen recepciones para los filtros seleccionados.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
