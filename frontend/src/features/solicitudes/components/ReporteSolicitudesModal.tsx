import React, { useState, useMemo, useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import { solicitudesApi } from '../api/solicitudesApi';
import { AlmacenRef, DepartamentoRef, SolicitudReporteParams } from '../types';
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
  Clock,
  CheckCircle2,
  Building2,
  Boxes,
  Truck,
  AlertCircle,
  Loader2,
  ShieldAlert,
  Timer,
} from 'lucide-react';

interface ReporteSolicitudesModalProps {
  isOpen: boolean;
  onClose: () => void;
  departamentos: DepartamentoRef[];
  almacenes: AlmacenRef[];
  initialEstado?: string;
  initialDepartamento?: string;
}

const formatDateInput = (d: Date): string => {
  const yyyy = d.getFullYear();
  const mm = String(d.getMonth() + 1).padStart(2, '0');
  const dd = String(d.getDate()).padStart(2, '0');
  return `${yyyy}-${mm}-${dd}`;
};

const formatHours = (hours?: number | null): string => {
  if (hours === null || hours === undefined) return 'N/D';
  if (hours < 1) return `${Math.round(hours * 60)} min`;
  if (hours >= 24) {
    const days = (hours / 24).toFixed(1);
    return `${hours.toFixed(1)} h (${days} d)`;
  }
  return `${hours.toFixed(1)} h`;
};

export const ReporteSolicitudesModal: React.FC<ReporteSolicitudesModalProps> = ({
  isOpen,
  onClose,
  departamentos,
  almacenes,
  initialEstado = 'ALL',
  initialDepartamento = 'ALL',
}) => {
  const [fechaInicio, setFechaInicio] = useState<string>('');
  const [fechaFin, setFechaFin] = useState<string>('');
  const [selectedEstado, setSelectedEstado] = useState<string>(initialEstado);
  const [selectedDepartamento, setSelectedDepartamento] = useState<string>(initialDepartamento);
  const [selectedAlmacen, setSelectedAlmacen] = useState<string>('ALL');
  const [exportingFormat, setExportingFormat] = useState<FormatoExportacion | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      setSelectedEstado(initialEstado);
      setSelectedDepartamento(initialDepartamento);
      setExportError(null);
    }
  }, [isOpen, initialEstado, initialDepartamento]);

  const queryParams: SolicitudReporteParams = useMemo(
    () => ({
      fecha_inicio: fechaInicio || undefined,
      fecha_fin: fechaFin || undefined,
      estado: selectedEstado === 'ALL' ? undefined : selectedEstado,
      id_departamento:
        selectedDepartamento === 'ALL' ? undefined : Number(selectedDepartamento),
      id_almacen: selectedAlmacen === 'ALL' ? undefined : Number(selectedAlmacen),
    }),
    [fechaInicio, fechaFin, selectedEstado, selectedDepartamento, selectedAlmacen]
  );

  const {
    data: reporte,
    isLoading,
    isFetching,
    error,
    refetch,
  } = useQuery({
    queryKey: ['solicitudes-reporte', queryParams],
    queryFn: () => solicitudesApi.getReporte(queryParams),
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
      await solicitudesApi.exportarReporte(formato, queryParams);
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
    const {
      resumen,
      filtros,
      por_departamento,
      por_almacen_despacho,
      top_productos,
      registros,
    } = reporte;
    const sla = resumen.tiempos_sla;

    const deptoHtml = por_departamento
      .map(
        (d) => `
      <tr>
        <td>${escapeHtml(d.etiqueta)}</td>
        <td class="num">${d.cantidad_registros}</td>
        <td class="num">${d.total_unidades.toLocaleString('es-ES')}</td>
        <td class="num">${(d.unidades_despachadas ?? 0).toLocaleString('es-ES')}</td>
        <td class="num">${d.porcentaje_unidades}%</td>
      </tr>`
      )
      .join('');

    const almHtml = por_almacen_despacho
      .map(
        (a) => `
      <tr>
        <td>${escapeHtml(a.etiqueta)} (${escapeHtml(a.sub_etiqueta || 'GENERAL')})</td>
        <td class="num">${a.cantidad_registros}</td>
        <td class="num">${a.total_unidades.toLocaleString('es-ES')}</td>
        <td class="num">${a.porcentaje_unidades}%</td>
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
        <td class="num">${p.cantidad_total.toLocaleString('es-ES')} ${escapeHtml(p.unidad_medida)}</td>
        <td class="num"><strong>${p.cantidad_secundaria.toLocaleString('es-ES')}</strong></td>
      </tr>`
      )
      .join('');

    const rowsHtml = registros
      .slice(0, 150)
      .map(
        (r) => `
      <tr>
        <td><strong>${escapeHtml(r.numero_solicitud)}</strong></td>
        <td>${escapeHtml(new Date(r.fecha_solicitud).toLocaleDateString('es-ES'))}</td>
        <td>${escapeHtml(r.departamento_solicitante)}</td>
        <td>${escapeHtml(r.solicitante)}</td>
        <td><span class="badge">${escapeHtml(r.estado)}</span></td>
        <td class="num">${r.unidades_solicitadas} / ${r.unidades_despachadas} (${r.cumplimiento_pct}%)</td>
        <td class="num">${formatHours(r.horas_ciclo_total)}</td>
      </tr>`
      )
      .join('');

    const bodyHtml = `
      <div class="report-header">
        <div>
          <h1>Reporte Analítico de Solicitudes, Despacho y SLA</h1>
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
        Dpto. ID: <strong>${escapeHtml(filtros.id_departamento ?? 'Todos')}</strong> |
        Almacén ID: <strong>${escapeHtml(filtros.id_almacen ?? 'Todos')}</strong>
      </div>

      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="label">Total Solicitudes</div>
          <div class="value">${resumen.total_solicitudes}</div>
          <div class="sub">Cerradas: ${resumen.total_cerradas} (${resumen.tasa_cierre_pct}%) | En curso: ${resumen.total_en_proceso + resumen.total_entrega_en_camino}</div>
        </div>
        <div class="kpi-card">
          <div class="label">Cumplimiento de Entrega</div>
          <div class="value">${resumen.tasa_cumplimiento_pct}%</div>
          <div class="sub">${resumen.total_unidades_despachadas.toLocaleString('es-ES')} desp. / ${resumen.total_unidades_solicitadas.toLocaleString('es-ES')} sol.</div>
        </div>
        <div class="kpi-card">
          <div class="label">Ciclo Promedio Total</div>
          <div class="value">${formatHours(sla.promedio_horas_ciclo_total)}</div>
          <div class="sub">Muestra de ${sla.muestras_ciclo_completo} solicitudes cerradas</div>
        </div>
        <div class="kpi-card">
          <div class="label">Cobertura</div>
          <div class="value">${resumen.departamentos_solicitantes} dptos.</div>
          <div class="sub">${resumen.productos_distintos} productos distintos solicitados</div>
        </div>
      </div>

      <h2>Métricas de Eficiencia Operativa (Tiempos Promedio entre Etapas)</h2>
      <table>
        <thead>
          <tr>
            <th>Creación → Aprob. Director</th>
            <th>Aprobación → Acept. Infraestructura</th>
            <th>Aceptación → Despacho Físico</th>
            <th>Despacho → Cierre / Conformidad</th>
            <th>Ciclo Total Completo</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>${formatHours(sla.promedio_horas_aprobacion_director)}</strong></td>
            <td><strong>${formatHours(sla.promedio_horas_aceptacion_infra)}</strong></td>
            <td><strong>${formatHours(sla.promedio_horas_despacho)}</strong></td>
            <td><strong>${formatHours(sla.promedio_horas_cierre_entrega)}</strong></td>
            <td><strong>${formatHours(sla.promedio_horas_ciclo_total)}</strong></td>
          </tr>
        </tbody>
      </table>

      <div class="two-col">
        <div>
          <h2>Demanda por Departamento Solicitante</h2>
          <table>
            <thead>
              <tr><th>Departamento</th><th class="num">Solic.</th><th class="num">Solicitadas</th><th class="num">Despachadas</th><th class="num">%</th></tr>
            </thead>
            <tbody>${deptoHtml || '<tr><td colspan="5">Sin datos</td></tr>'}</tbody>
          </table>
        </div>
        <div>
          <h2>Salidas por Almacén de Despacho</h2>
          <table>
            <thead>
              <tr><th>Almacén</th><th class="num">Desp.</th><th class="num">Unidades</th><th class="num">%</th></tr>
            </thead>
            <tbody>${almHtml || '<tr><td colspan="4">Sin despachos</td></tr>'}</tbody>
          </table>
        </div>
      </div>

      <h2>Top Productos Más Solicitados</h2>
      <table>
        <thead>
          <tr><th class="num">#</th><th>SKU</th><th>Producto</th><th>Categoría</th><th class="num">Frec.</th><th class="num">Solicitadas</th><th class="num">Despachadas</th></tr>
        </thead>
        <tbody>${topProdHtml || '<tr><td colspan="7">Sin datos</td></tr>'}</tbody>
      </table>

      <div class="page-break"></div>
      <h2>Trazabilidad de Solicitudes (${registros.length}${registros.length > 150 ? ' — mostrando primeras 150; use XLSX/CSV para el dataset completo' : ''})</h2>
      <table>
        <thead>
          <tr><th>Nº Solicitud</th><th>Fecha</th><th>Departamento</th><th>Solicitante</th><th>Estado</th><th class="num">Sol / Desp (%)</th><th class="num">Ciclo Total</th></tr>
        </thead>
        <tbody>${rowsHtml || '<tr><td colspan="7">Sin registros</td></tr>'}</tbody>
      </table>
    `;

    openPrintableReportWindow('Reporte Analítico de Solicitudes y Despacho', bodyHtml);
  };

  const maxMensual = useMemo(() => {
    if (!reporte?.serie_mensual?.length) return 1;
    return Math.max(...reporte.serie_mensual.map((s) => s.total_unidades), 1);
  }, [reporte]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-sm p-3 sm:p-5 overflow-y-auto">
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-6xl max-h-[94vh] flex flex-col overflow-hidden border border-slate-200 animate-in fade-in zoom-in-95 duration-150">
        {/* Header */}
        <div className="px-6 py-4 bg-gradient-to-r from-blue-700 to-indigo-700 text-white flex items-center justify-between shrink-0">
          <div className="flex items-center gap-3">
            <div className="p-2.5 bg-white/15 rounded-xl border border-white/20">
              <BarChart3 className="w-6 h-6 text-white" />
            </div>
            <div>
              <h3 className="text-lg font-bold tracking-tight">
                Generación de Reportes y Estudios — Solicitudes y Despacho
              </h3>
              <p className="text-xs text-blue-100 mt-0.5">
                Estudio de demanda departamental, cumplimiento de entregas, tiempos de respuesta (SLA) y exportación de datos.
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-blue-100 hover:text-white hover:bg-white/15 transition-colors"
            title="Cerrar"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Filtros del Estudio */}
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
                  className="px-2.5 py-1 text-xs font-medium rounded-lg bg-white border border-slate-200 text-slate-700 hover:bg-blue-50 hover:border-blue-300 hover:text-blue-800 transition-colors"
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
              <RefreshCw className={`w-3.5 h-3.5 ${isFetching ? 'animate-spin text-blue-600' : ''}`} />
              Actualizar Vista
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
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
                  className="w-full pl-8 pr-2.5 py-1.5 text-xs bg-white border border-slate-300 rounded-lg focus:ring-blue-500 focus:border-blue-500"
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
                  className="w-full pl-8 pr-2.5 py-1.5 text-xs bg-white border border-slate-300 rounded-lg focus:ring-blue-500 focus:border-blue-500"
                />
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                Estado del Flujo
              </label>
              <select
                value={selectedEstado}
                onChange={(e) => setSelectedEstado(e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs bg-white border border-slate-300 rounded-lg focus:ring-blue-500 focus:border-blue-500"
              >
                <option value="ALL">Todos los Estados</option>
                <option value="Abierto">Abierto</option>
                <option value="En Proceso">En Proceso</option>
                <option value="Entrega en Camino">Entrega en Camino</option>
                <option value="Cerrado">Cerrado</option>
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                Departamento Solicitante
              </label>
              <select
                value={selectedDepartamento}
                onChange={(e) => setSelectedDepartamento(e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs bg-white border border-slate-300 rounded-lg focus:ring-blue-500 focus:border-blue-500"
              >
                <option value="ALL">Todos los Dptos.</option>
                {departamentos.map((d) => {
                  const idVal = d.id ?? d.id_departamento;
                  return (
                    <option key={idVal} value={String(idVal)}>
                      {d.nombre}
                    </option>
                  );
                })}
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                Almacén de Despacho
              </label>
              <select
                value={selectedAlmacen}
                onChange={(e) => setSelectedAlmacen(e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs bg-white border border-slate-300 rounded-lg focus:ring-blue-500 focus:border-blue-500"
              >
                <option value="ALL">Todos los Almacenes</option>
                {almacenes.map((a) => (
                  <option key={a.id} value={String(a.id)}>
                    {a.nombre} [{a.tipo}]
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>

        {/* Barra de Descarga */}
        <div className="px-6 py-3 bg-white border-b border-slate-200 flex flex-wrap items-center justify-between gap-3 shrink-0">
          <span className="text-xs font-semibold text-slate-600">
            Exportar estudio de solicitudes y métricas SLA:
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

        {/* Contenido Analítico */}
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
                  'No fue posible cargar el reporte analítico de solicitudes.'}
              </span>
            </div>
          ) : isLoading || !reporte ? (
            <div className="py-16 flex flex-col items-center justify-center text-slate-400">
              <Loader2 className="w-8 h-8 animate-spin text-blue-600 mb-3" />
              <span className="text-sm font-medium">Calculando métricas y tiempos de ciclo...</span>
            </div>
          ) : (
            <>
              {/* Tarjetas KPI Principales */}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
                  <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
                    <span>Total Solicitudes</span>
                    <CheckCircle2 className="w-4 h-4 text-blue-600" />
                  </div>
                  <p className="text-2xl font-bold text-slate-900 mt-1">
                    {reporte.resumen.total_solicitudes}
                  </p>
                  <p className="text-[11px] text-slate-500 mt-1">
                    Cerradas:{' '}
                    <strong className="text-emerald-700">
                      {reporte.resumen.total_cerradas} ({reporte.resumen.tasa_cierre_pct}%)
                    </strong>
                  </p>
                </div>

                <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
                  <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
                    <span>Tasa de Cumplimiento</span>
                    <Truck className="w-4 h-4 text-emerald-600" />
                  </div>
                  <p className="text-2xl font-bold text-slate-900 mt-1">
                    {reporte.resumen.tasa_cumplimiento_pct}%
                  </p>
                  <p className="text-[11px] text-slate-500 mt-1">
                    <strong className="text-slate-700">
                      {reporte.resumen.total_unidades_despachadas.toLocaleString('es-ES')}
                    </strong>{' '}
                    desp. / {reporte.resumen.total_unidades_solicitadas.toLocaleString('es-ES')} sol.
                  </p>
                </div>

                <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
                  <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
                    <span>Ciclo Promedio Total</span>
                    <Timer className="w-4 h-4 text-indigo-600" />
                  </div>
                  <p className="text-2xl font-bold text-slate-900 mt-1">
                    {formatHours(reporte.resumen.tiempos_sla.promedio_horas_ciclo_total)}
                  </p>
                  <p className="text-[11px] text-slate-500 mt-1">
                    Basado en{' '}
                    <strong className="text-slate-700">
                      {reporte.resumen.tiempos_sla.muestras_ciclo_completo}
                    </strong>{' '}
                    casos cerrados
                  </p>
                </div>

                <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
                  <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
                    <span>Cobertura y Catálogo</span>
                    <Building2 className="w-4 h-4 text-amber-600" />
                  </div>
                  <p className="text-2xl font-bold text-slate-900 mt-1">
                    {reporte.resumen.departamentos_solicitantes} dptos.
                  </p>
                  <p className="text-[11px] text-slate-500 mt-1">
                    <strong className="text-slate-700">{reporte.resumen.productos_distintos}</strong>{' '}
                    productos distintos
                  </p>
                </div>
              </div>

              {/* Bloque de Tiempos de Ciclo (SLA por Etapa) */}
              <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
                <div className="flex items-center justify-between mb-3">
                  <h4 className="text-xs font-bold uppercase text-slate-700 flex items-center gap-1.5">
                    <Clock className="w-4 h-4 text-indigo-600" />
                    <span>Tiempos Promedio de Atención por Etapa del Flujo (SLA)</span>
                  </h4>
                  <span className="text-[11px] text-slate-400">
                    Útil para identificar cuellos de botella en estudios operativos
                  </span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                  <div className="p-3 rounded-lg bg-amber-50/70 border border-amber-200">
                    <span className="text-[10px] font-bold uppercase text-amber-800 block">
                      1. Creación → Aprob. Director
                    </span>
                    <span className="text-lg font-bold text-slate-900 mt-1 block">
                      {formatHours(reporte.resumen.tiempos_sla.promedio_horas_aprobacion_director)}
                    </span>
                  </div>
                  <div className="p-3 rounded-lg bg-blue-50/70 border border-blue-200">
                    <span className="text-[10px] font-bold uppercase text-blue-800 block">
                      2. Aprobación → Acept. Infraestructura
                    </span>
                    <span className="text-lg font-bold text-slate-900 mt-1 block">
                      {formatHours(reporte.resumen.tiempos_sla.promedio_horas_aceptacion_infra)}
                    </span>
                  </div>
                  <div className="p-3 rounded-lg bg-indigo-50/70 border border-indigo-200">
                    <span className="text-[10px] font-bold uppercase text-indigo-800 block">
                      3. Aceptación → Despacho Físico
                    </span>
                    <span className="text-lg font-bold text-slate-900 mt-1 block">
                      {formatHours(reporte.resumen.tiempos_sla.promedio_horas_despacho)}
                    </span>
                  </div>
                  <div className="p-3 rounded-lg bg-emerald-50/70 border border-emerald-200">
                    <span className="text-[10px] font-bold uppercase text-emerald-800 block">
                      4. Despacho → Cierre / Conformidad
                    </span>
                    <span className="text-lg font-bold text-slate-900 mt-1 block">
                      {formatHours(reporte.resumen.tiempos_sla.promedio_horas_cierre_entrega)}
                    </span>
                  </div>
                </div>
              </div>

              {/* Gráficos Analíticos */}
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                {/* Demanda por Departamento */}
                <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
                  <h4 className="text-xs font-bold uppercase text-slate-700 mb-3">
                    Demanda por Departamento Solicitante
                  </h4>
                  {reporte.por_departamento.length === 0 ? (
                    <p className="text-xs text-slate-400 py-6 text-center">Sin datos</p>
                  ) : (
                    <div className="space-y-3">
                      {reporte.por_departamento.map((d) => (
                        <div key={d.clave} className="space-y-1">
                          <div className="flex justify-between text-xs">
                            <span className="font-medium text-slate-700 truncate max-w-[165px]" title={d.etiqueta}>
                              {d.etiqueta}
                            </span>
                            <span className="font-bold text-slate-900">
                              {d.total_unidades} sol. ({d.porcentaje_unidades}%)
                            </span>
                          </div>
                          <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                            <div
                              className="h-full bg-blue-600 rounded-full"
                              style={{ width: `${Math.max(d.porcentaje_unidades, 2)}%` }}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Salidas por Almacén */}
                <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
                  <h4 className="text-xs font-bold uppercase text-slate-700 mb-3">
                    Salidas Despachadas por Almacén
                  </h4>
                  {reporte.por_almacen_despacho.length === 0 ? (
                    <p className="text-xs text-slate-400 py-6 text-center">
                      Sin despachos registrados en el período
                    </p>
                  ) : (
                    <div className="space-y-3">
                      {reporte.por_almacen_despacho.map((a) => (
                        <div key={a.clave} className="space-y-1">
                          <div className="flex justify-between text-xs">
                            <span className="font-medium text-slate-700 truncate max-w-[165px]" title={a.etiqueta}>
                              {a.etiqueta}
                            </span>
                            <span className="font-bold text-slate-900">
                              {a.total_unidades} uds ({a.porcentaje_unidades}%)
                            </span>
                          </div>
                          <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                            <div
                              className="h-full bg-indigo-500 rounded-full"
                              style={{ width: `${Math.max(a.porcentaje_unidades, 2)}%` }}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Serie Mensual */}
                <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
                  <h4 className="text-xs font-bold uppercase text-slate-700 mb-3">
                    Tendencia Mensual (Unidades Solicitadas)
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
                            title={`${m.periodo}: ${m.total_unidades} solicitadas / ${m.unidades_secundarias} despachadas (${m.cantidad_registros} solicitudes)`}
                          >
                            <span className="text-[10px] font-bold text-slate-700 mb-1">
                              {m.total_unidades}
                            </span>
                            <div className="w-full max-w-[32px] bg-slate-100 rounded-t-md flex-1 flex items-end overflow-hidden">
                              <div
                                className="w-full bg-blue-600 group-hover:bg-blue-700 transition-all rounded-t-md"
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
                  <h4 className="text-xs font-bold uppercase text-slate-700 flex items-center gap-1.5">
                    <Boxes className="w-4 h-4 text-blue-600" />
                    <span>Top Productos con Mayor Demanda (Máx. 15)</span>
                  </h4>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs text-slate-600">
                    <thead className="bg-slate-50 text-slate-700 font-bold uppercase text-[10px] border-b border-slate-200">
                      <tr>
                        <th className="px-4 py-2.5">SKU</th>
                        <th className="px-4 py-2.5">Producto</th>
                        <th className="px-4 py-2.5">Categoría</th>
                        <th className="px-4 py-2.5 text-center">Solicitudes</th>
                        <th className="px-4 py-2.5 text-right">Solicitadas</th>
                        <th className="px-4 py-2.5 text-right">Despachadas</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {reporte.top_productos.length === 0 ? (
                        <tr>
                          <td colSpan={6} className="text-center py-6 text-slate-400">
                            No hay productos solicitados en el rango seleccionado.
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
                            <td className="px-4 py-2 text-right font-semibold text-slate-800">
                              {p.cantidad_total.toLocaleString('es-ES')} {p.unidad_medida}
                            </td>
                            <td className="px-4 py-2 text-right font-bold text-emerald-700">
                              {p.cantidad_secundaria.toLocaleString('es-ES')}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Muestra de Registros Trazables */}
              <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
                  <h4 className="text-xs font-bold uppercase text-slate-700">
                    Vista Previa de Solicitudes y Tiempos ({reporte.registros.length} registros)
                  </h4>
                  <span className="text-[11px] text-slate-400">
                    Para el dataset desagregado por producto y almacén use Excel o CSV
                  </span>
                </div>
                <div className="overflow-x-auto max-h-64">
                  <table className="w-full text-left text-xs text-slate-600">
                    <thead className="bg-slate-50 text-slate-700 font-bold uppercase text-[10px] border-b border-slate-200 sticky top-0">
                      <tr>
                        <th className="px-4 py-2">Nº Solicitud</th>
                        <th className="px-4 py-2">Fecha</th>
                        <th className="px-4 py-2">Departamento</th>
                        <th className="px-4 py-2">Estado</th>
                        <th className="px-4 py-2 text-right">Cumplimiento</th>
                        <th className="px-4 py-2 text-right">Ciclo Total</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {reporte.registros.slice(0, 50).map((r) => (
                        <tr key={r.id} className="hover:bg-slate-50">
                          <td className="px-4 py-2 font-mono font-semibold text-blue-700">
                            {r.numero_solicitud}
                          </td>
                          <td className="px-4 py-2 whitespace-nowrap">
                            {new Date(r.fecha_solicitud).toLocaleDateString('es-ES')}
                          </td>
                          <td className="px-4 py-2">{r.departamento_solicitante}</td>
                          <td className="px-4 py-2">
                            <span className="inline-block px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-100 text-slate-800 border border-slate-200">
                              {r.estado}
                            </span>
                          </td>
                          <td className="px-4 py-2 text-right">
                            {r.unidades_despachadas}/{r.unidades_solicitadas} ({r.cumplimiento_pct}%)
                          </td>
                          <td className="px-4 py-2 text-right font-mono">
                            {formatHours(r.horas_ciclo_total)}
                          </td>
                        </tr>
                      ))}
                      {reporte.registros.length === 0 && (
                        <tr>
                          <td colSpan={6} className="text-center py-6 text-slate-400">
                            No existen solicitudes para los filtros seleccionados.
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
