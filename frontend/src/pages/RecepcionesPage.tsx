import React, { useState, useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useRecepciones } from '../features/recepciones/hooks/useRecepciones';
import { Recepcion } from '../features/recepciones/types';
import { RecepcionesStats } from '../features/recepciones/components/RecepcionesStats';
import { RecepcionesList } from '../features/recepciones/components/RecepcionesList';
import { CreateRecepcionModal } from '../features/recepciones/components/CreateRecepcionModal';
import { RecepcionDetailModal } from '../features/recepciones/components/RecepcionDetailModal';
import { AnularRecepcionModal } from '../features/recepciones/components/AnularRecepcionModal';
import { EditRecepcionModal } from '../features/recepciones/components/EditRecepcionModal';
import { DeleteRecepcionModal } from '../features/recepciones/components/DeleteRecepcionModal';
import { ReporteRecepcionesModal } from '../features/recepciones/components/ReporteRecepcionesModal';
import { BarChart3 } from 'lucide-react';

export const RecepcionesPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();

  // Estados de modales
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [isReportOpen, setIsReportOpen] = useState(false);
  const [selectedRecepcion, setSelectedRecepcion] = useState<Recepcion | null>(null);
  const [anularTarget, setAnularTarget] = useState<Recepcion | null>(null);
  const [editTarget, setEditTarget] = useState<Recepcion | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Recepcion | null>(null);

  // Parámetros preseleccionados pasados por URL (interconexión desde Almacenes o Productos)
  const [defaultAlmacenId, setDefaultAlmacenId] = useState<number | undefined>(undefined);
  const [defaultProductoId, setDefaultProductoId] = useState<number | undefined>(undefined);

  // Filtros
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedAlmacen, setSelectedAlmacen] = useState('ALL');
  const [selectedEstado, setSelectedEstado] = useState('ALL');

  const { stats, almacenes, isLoadingStats, anularRecepcion, isAnulando } = useRecepciones();

  // Detectar parámetros de URL al montar
  useEffect(() => {
    const shouldCreate = searchParams.get('crear');
    const almacenParam = searchParams.get('almacen');
    const productoParam = searchParams.get('producto');

    if (almacenParam) {
      const almId = Number(almacenParam);
      if (!isNaN(almId)) {
        setDefaultAlmacenId(almId);
        setSelectedAlmacen(String(almId));
      }
    }

    if (productoParam) {
      const prodId = Number(productoParam);
      if (!isNaN(prodId)) {
        setDefaultProductoId(prodId);
      }
    }

    if (shouldCreate === 'true') {
      setIsCreateOpen(true);
      // Limpiar query param para evitar reapertura accidental al refrescar
      const newParams = new URLSearchParams(searchParams);
      newParams.delete('crear');
      setSearchParams(newParams, { replace: true });
    }
  }, [searchParams, setSearchParams]);

  const handleOpenDetail = (recepcion: Recepcion) => {
    setSelectedRecepcion(recepcion);
  };

  const handleOpenAnular = (recepcion: Recepcion) => {
    setAnularTarget(recepcion);
  };

  const handleConfirmAnular = async (motivo: string) => {
    if (!anularTarget) return;
    await anularRecepcion({ id: anularTarget.id, motivo });
    // Si estaba abierto el detalle de esta misma recepción, actualizar estado local
    if (selectedRecepcion && selectedRecepcion.id === anularTarget.id) {
      setSelectedRecepcion({ ...selectedRecepcion, estado: 'ANULADA' });
    }
  };

  return (
    <div className="space-y-6">
      {/* Encabezado */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-800 tracking-tight">
            Entradas & Recepciones de Mercancía
          </h2>
          <p className="text-sm text-slate-500 mt-1">
            Gestión y registro de aprovisionamiento, inspección de insumos e incremento de inventario en infraestructura.
          </p>
        </div>
        <button
          onClick={() => setIsReportOpen(true)}
          className="inline-flex items-center gap-2 px-4 py-2 text-xs font-bold text-emerald-800 bg-emerald-50 hover:bg-emerald-100 border border-emerald-300 rounded-xl shadow-sm transition-colors shrink-0"
        >
          <BarChart3 className="w-4 h-4 text-emerald-600" />
          <span>Generar Reporte / Estudios</span>
        </button>
      </div>

      {/* Métricas KPI */}
      <RecepcionesStats stats={stats} isLoading={isLoadingStats} />

      {/* Lista con Filtros y Acciones */}
      <RecepcionesList
        onOpenCreate={() => setIsCreateOpen(true)}
        onOpenDetail={handleOpenDetail}
        onOpenAnular={handleOpenAnular}
        onOpenEdit={(rec) => setEditTarget(rec)}
        onOpenDelete={(rec) => setDeleteTarget(rec)}
        searchTerm={searchTerm}
        setSearchTerm={setSearchTerm}
        selectedAlmacen={selectedAlmacen}
        setSelectedAlmacen={setSelectedAlmacen}
        selectedEstado={selectedEstado}
        setSelectedEstado={setSelectedEstado}
      />

      {/* Modal: Crear Recepción */}
      <CreateRecepcionModal
        isOpen={isCreateOpen}
        onClose={() => {
          setIsCreateOpen(false);
          setDefaultAlmacenId(undefined);
          setDefaultProductoId(undefined);
        }}
        defaultAlmacenId={defaultAlmacenId}
        defaultProductoId={defaultProductoId}
      />

      {/* Modal: Detalle / Albarán de Recepción */}
      <RecepcionDetailModal
        recepcion={selectedRecepcion}
        isOpen={!!selectedRecepcion}
        onClose={() => setSelectedRecepcion(null)}
        onAnular={(rec) => {
          setSelectedRecepcion(null);
          setAnularTarget(rec);
        }}
        onEdit={(rec) => {
          setSelectedRecepcion(null);
          setEditTarget(rec);
        }}
        onDelete={(rec) => {
          setSelectedRecepcion(null);
          setDeleteTarget(rec);
        }}
      />

      {/* Modal: Confirmación de Anulación */}
      <AnularRecepcionModal
        recepcion={anularTarget}
        isOpen={!!anularTarget}
        isLoading={isAnulando}
        onClose={() => setAnularTarget(null)}
        onConfirm={handleConfirmAnular}
      />

      {/* Modal: Edición de Recepción y Reasignación de Almacén (Solo Administrador) */}
      <EditRecepcionModal
        recepcion={editTarget}
        isOpen={!!editTarget}
        onClose={() => setEditTarget(null)}
      />

      {/* Modal: Eliminación Completa de Recepción (Solo Administrador) */}
      <DeleteRecepcionModal
        recepcion={deleteTarget}
        isOpen={!!deleteTarget}
        onClose={() => setDeleteTarget(null)}
      />

      {/* Modal: Centro de Reportes Analíticos y Exportación */}
      <ReporteRecepcionesModal
        isOpen={isReportOpen}
        onClose={() => setIsReportOpen(false)}
        almacenes={almacenes}
        initialAlmacen={selectedAlmacen}
        initialEstado={selectedEstado}
      />
    </div>
  );
};
