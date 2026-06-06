import { FormEvent, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, apiError } from '../api/client';
import PageHeader from '../components/PageHeader';
import Modal from '../components/Modal';
import OCRScanButton from '../components/OCRScanButton';
import type { InventoryCategory, InventoryItem, InventoryMovement, MovementDirection } from '../types';

export default function InventoryPage() {
  const [tab, setTab] = useState<'items' | 'movements'>('items');
  const [showItem, setShowItem] = useState(false);
  const [showMove, setShowMove] = useState(false);

  return (
    <div>
      <PageHeader
        title="Inventory"
        description="Items, stock levels, and movements (deliveries in / usage out)"
        actions={
          <>
            <button onClick={() => setShowItem(true)} className="btn-secondary">+ Item</button>
            <button onClick={() => setShowMove(true)} className="btn-primary">+ Movement</button>
          </>
        }
      />
      <div className="p-6 space-y-4">
        <div className="flex gap-2 border-b border-gray-200">
          <Tab active={tab === 'items'} onClick={() => setTab('items')}>Items & Stock</Tab>
          <Tab active={tab === 'movements'} onClick={() => setTab('movements')}>Movements</Tab>
        </div>
        {tab === 'items' ? <ItemsTable /> : <MovementsTable />}
      </div>
      <AddItemModal open={showItem} onClose={() => setShowItem(false)} />
      <AddMovementModal open={showMove} onClose={() => setShowMove(false)} />
    </div>
  );
}

function Tab({ active, onClick, children }: any) {
  return (
    <button onClick={onClick}
      className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px ${
        active ? 'border-brand-600 text-brand-700' : 'border-transparent text-gray-500 hover:text-gray-700'
      }`}>
      {children}
    </button>
  );
}

function ItemsTable() {
  const items = useQuery({
    queryKey: ['inventory-items'],
    queryFn: () => api.get<InventoryItem[]>('/inventory/items').then((r) => r.data),
  });
  return (
    <div className="card overflow-hidden">
      <table className="min-w-full text-sm">
        <thead className="bg-gray-50 text-left">
          <tr>
            <th className="px-4 py-2 font-medium">Name</th>
            <th className="px-4 py-2 font-medium">Category</th>
            <th className="px-4 py-2 font-medium">Unit</th>
            <th className="px-4 py-2 font-medium text-right">Stock</th>
            <th className="px-4 py-2 font-medium text-right">Reorder At</th>
          </tr>
        </thead>
        <tbody>
          {items.data?.map((i) => {
            const low = i.reorder_threshold != null && i.current_stock <= i.reorder_threshold;
            return (
              <tr key={i.id} className="border-t border-gray-100">
                <td className="px-4 py-2">{i.name}</td>
                <td className="px-4 py-2 capitalize">{i.category}</td>
                <td className="px-4 py-2">{i.unit}</td>
                <td className={`px-4 py-2 text-right font-mono ${low ? 'text-red-600 font-semibold' : ''}`}>
                  {Number(i.current_stock).toFixed(2)}
                </td>
                <td className="px-4 py-2 text-right font-mono text-gray-500">
                  {i.reorder_threshold != null ? Number(i.reorder_threshold).toFixed(2) : '—'}
                </td>
              </tr>
            );
          })}
          {items.data?.length === 0 && (
            <tr><td colSpan={5} className="text-center text-gray-400 py-8">No items yet. Add one to get started.</td></tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

function MovementsTable() {
  const moves = useQuery({
    queryKey: ['inventory-movements'],
    queryFn: () => api.get<InventoryMovement[]>('/inventory/movements').then((r) => r.data),
  });
  return (
    <div className="card overflow-hidden">
      <table className="min-w-full text-sm">
        <thead className="bg-gray-50 text-left">
          <tr>
            <th className="px-4 py-2 font-medium">Date</th>
            <th className="px-4 py-2 font-medium">Item</th>
            <th className="px-4 py-2 font-medium">Direction</th>
            <th className="px-4 py-2 font-medium text-right">Qty</th>
            <th className="px-4 py-2 font-medium text-right">Unit Cost</th>
            <th className="px-4 py-2 font-medium">Source / Dest</th>
            <th className="px-4 py-2 font-medium">Ref</th>
          </tr>
        </thead>
        <tbody>
          {moves.data?.map((m) => (
            <tr key={m.id} className="border-t border-gray-100">
              <td className="px-4 py-2">{m.movement_date}</td>
              <td className="px-4 py-2 font-mono">#{m.item_id}</td>
              <td className="px-4 py-2">
                <span className={`badge ${m.direction === 'in' ? 'bg-green-100 text-green-800' : 'bg-orange-100 text-orange-800'}`}>
                  {m.direction}
                </span>
              </td>
              <td className="px-4 py-2 text-right font-mono">{Number(m.quantity).toFixed(2)}</td>
              <td className="px-4 py-2 text-right font-mono">{m.unit_cost != null ? `$${Number(m.unit_cost).toFixed(2)}` : '—'}</td>
              <td className="px-4 py-2">{m.source_or_destination || '—'}</td>
              <td className="px-4 py-2 text-gray-500">{m.reference || '—'}</td>
            </tr>
          ))}
          {moves.data?.length === 0 && (
            <tr><td colSpan={7} className="text-center text-gray-400 py-8">No movements yet.</td></tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

function AddItemModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const [form, setForm] = useState({
    name: '', category: 'feed' as InventoryCategory, unit: '',
    reorder_threshold: '', notes: '',
  });
  const [error, setError] = useState<string | null>(null);
  const [ocrScanId, setOcrScanId] = useState<number | null>(null);

  const mut = useMutation({
    mutationFn: (p: any) => api.post('/inventory/items', p),
    onSuccess: async (resp) => {
      if (ocrScanId && resp.data?.id) {
        try {
          const fd = new FormData();
          fd.append('entity_type', 'inventory_item');
          fd.append('entity_id', String(resp.data.id));
          await api.post(`/ocr/scans/${ocrScanId}/link`, fd);
        } catch { /* non-fatal */ }
      }
      qc.invalidateQueries({ queryKey: ['inventory-items'] });
      qc.invalidateQueries({ queryKey: ['inventory-low'] });
      setOcrScanId(null);
      onClose();
    },
    onError: (e) => setError(apiError(e)),
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    mut.mutate({
      name: form.name,
      category: form.category,
      unit: form.unit,
      reorder_threshold: form.reorder_threshold ? Number(form.reorder_threshold) : null,
      notes: form.notes || null,
    });
  }

  function applyOCR(values: Record<string, any>, scanId: number) {
    setOcrScanId(scanId);
    const validCategories: InventoryCategory[] = ['feed', 'supplies', 'medicine', 'chemicals', 'other'];
    setForm((prev) => ({
      ...prev,
      name: values.name != null ? String(values.name) : prev.name,
      category: (validCategories.includes(values.category) ? values.category : prev.category) as InventoryCategory,
      unit: values.unit != null ? String(values.unit) : prev.unit,
      reorder_threshold: values.reorder_threshold != null ? String(values.reorder_threshold) : prev.reorder_threshold,
      notes: values.notes != null ? String(values.notes) : prev.notes,
    }));
  }

  return (
    <Modal open={open} onClose={onClose} title="Add Inventory Item">
      <form onSubmit={onSubmit} className="space-y-3">
        <div className="flex justify-end">
          <OCRScanButton
            documentType="inventory_item"
            fieldMap={{
              name: 'name',
              category: 'category',
              unit: 'unit',
              reorder_threshold: 'reorder_threshold',
              notes: 'notes',
            }}
            onApply={applyOCR}
            label="📷 Scan Item Spec"
          />
        </div>
        <div>
          <label className="label">Name *</label>
          <input required className="input" value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })} />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="label">Category *</label>
            <select className="input" value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value as InventoryCategory })}>
              <option value="feed">Feed</option>
              <option value="supplies">Supplies</option>
              <option value="medicine">Medicine</option>
              <option value="chemicals">Chemicals</option>
              <option value="other">Other</option>
            </select>
          </div>
          <div>
            <label className="label">Unit *</label>
            <input required className="input" placeholder="kg, L, bag, dose…"
              value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })} />
          </div>
        </div>
        <div>
          <label className="label">Reorder Threshold</label>
          <input type="number" step="0.01" min="0" className="input"
            value={form.reorder_threshold}
            onChange={(e) => setForm({ ...form, reorder_threshold: e.target.value })} />
        </div>
        <div>
          <label className="label">Notes</label>
          <textarea className="input" rows={2} value={form.notes}
            onChange={(e) => setForm({ ...form, notes: e.target.value })} />
        </div>
        {error && <div className="text-red-700 text-sm bg-red-50 p-2 rounded">{error}</div>}
        <div className="flex justify-end gap-2 pt-2">
          <button type="button" onClick={onClose} className="btn-secondary">Cancel</button>
          <button type="submit" disabled={mut.isPending} className="btn-primary">
            {mut.isPending ? 'Saving…' : 'Save'}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function AddMovementModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const items = useQuery({
    queryKey: ['inventory-items-for-move'],
    queryFn: () => api.get<InventoryItem[]>('/inventory/items').then((r) => r.data),
    enabled: open,
  });

  const [form, setForm] = useState({
    item_id: '', direction: 'in' as MovementDirection,
    quantity: '', unit_cost: '',
    movement_date: new Date().toISOString().slice(0, 10),
    source_or_destination: '', reference: '', notes: '',
  });
  const [error, setError] = useState<string | null>(null);
  const [ocrScanId, setOcrScanId] = useState<number | null>(null);
  const [ocrHint, setOcrHint] = useState<string | null>(null);

  const mut = useMutation({
    mutationFn: (p: any) => api.post('/inventory/movements', p),
    onSuccess: async (resp) => {
      // If a scan contributed to this movement, link it
      if (ocrScanId && resp.data?.id) {
        try {
          const fd = new FormData();
          fd.append('entity_type', 'inventory_movement');
          fd.append('entity_id', String(resp.data.id));
          await api.post(`/ocr/scans/${ocrScanId}/link`, fd);
        } catch { /* non-fatal */ }
      }
      qc.invalidateQueries({ queryKey: ['inventory-movements'] });
      qc.invalidateQueries({ queryKey: ['inventory-items'] });
      qc.invalidateQueries({ queryKey: ['inventory-low'] });
      setOcrScanId(null);
      setOcrHint(null);
      onClose();
    },
    onError: (e) => setError(apiError(e)),
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    mut.mutate({
      item_id: Number(form.item_id),
      direction: form.direction,
      quantity: Number(form.quantity),
      unit_cost: form.unit_cost ? Number(form.unit_cost) : null,
      movement_date: form.movement_date,
      source_or_destination: form.source_or_destination || null,
      reference: form.reference || null,
      notes: form.notes || null,
    });
  }

  function applyOCR(values: Record<string, any>, scanId: number) {
    setOcrScanId(scanId);
    // Try to match item_name to an existing item
    const itemName: string | undefined = values.item_name;
    let matchedItemId = '';
    let unmatched = false;
    if (itemName && items.data) {
      const match = items.data.find(
        (i) => i.name.toLowerCase() === String(itemName).toLowerCase(),
      );
      if (match) matchedItemId = String(match.id);
      else unmatched = true;
    }
    setForm((prev) => ({
      ...prev,
      item_id: matchedItemId || prev.item_id,
      quantity: values.quantity != null ? String(values.quantity) : prev.quantity,
      unit_cost: values.unit_cost != null ? String(values.unit_cost) : prev.unit_cost,
      movement_date: values.movement_date || prev.movement_date,
      source_or_destination: values.source_or_destination || prev.source_or_destination,
      reference: values.reference || prev.reference,
      direction: 'in',  // delivery receipts are always inbound
    }));
    setOcrHint(unmatched
      ? `OCR detected item "${itemName}" but no matching item exists. Create it first or pick manually.`
      : `OCR scan ${scanId} applied. Review the fields below and save.`
    );
  }

  return (
    <Modal open={open} onClose={onClose} title="Add Inventory Movement">
      <form onSubmit={onSubmit} className="space-y-3">
        <div className="flex justify-end">
          <OCRScanButton
            documentType="inventory_delivery"
            fieldMap={{
              item_name: 'item_name',
              quantity: 'quantity',
              unit: 'unit',
              unit_cost: 'unit_cost',
              movement_date: 'movement_date',
              source_or_destination: 'source_or_destination',
              reference: 'reference',
            }}
            onApply={applyOCR}
            label="📷 Scan Delivery Receipt"
          />
        </div>
        {ocrHint && (
          <div className="bg-blue-50 border border-blue-200 text-blue-800 text-xs p-2 rounded">
            {ocrHint}
          </div>
        )}
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="label">Direction *</label>
            <select className="input" value={form.direction}
              onChange={(e) => setForm({ ...form, direction: e.target.value as MovementDirection })}>
              <option value="in">In (received / delivery)</option>
              <option value="out">Out (used / disposed)</option>
            </select>
          </div>
          <div>
            <label className="label">Date *</label>
            <input type="date" required className="input" value={form.movement_date}
              onChange={(e) => setForm({ ...form, movement_date: e.target.value })} />
          </div>
        </div>
        <div>
          <label className="label">Item *</label>
          <select required className="input" value={form.item_id}
            onChange={(e) => setForm({ ...form, item_id: e.target.value })}>
            <option value="">Select item…</option>
            {items.data?.map((i) => (
              <option key={i.id} value={i.id}>
                {i.name} ({i.unit})
              </option>
            ))}
          </select>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="label">Quantity *</label>
            <input required type="number" step="0.01" min="0.01" className="input"
              value={form.quantity} onChange={(e) => setForm({ ...form, quantity: e.target.value })} />
          </div>
          <div>
            <label className="label">Unit Cost</label>
            <input type="number" step="0.01" min="0" className="input"
              value={form.unit_cost} onChange={(e) => setForm({ ...form, unit_cost: e.target.value })} />
          </div>
        </div>
        <div>
          <label className="label">Source / Destination</label>
          <input className="input" placeholder="Supplier name, or where it went"
            value={form.source_or_destination}
            onChange={(e) => setForm({ ...form, source_or_destination: e.target.value })} />
        </div>
        <div>
          <label className="label">Reference (PO #, receipt #)</label>
          <input className="input" value={form.reference}
            onChange={(e) => setForm({ ...form, reference: e.target.value })} />
        </div>
        <div>
          <label className="label">Notes</label>
          <input className="input" value={form.notes}
            onChange={(e) => setForm({ ...form, notes: e.target.value })} />
        </div>
        {error && <div className="text-red-700 text-sm bg-red-50 p-2 rounded">{error}</div>}
        <div className="flex justify-end gap-2 pt-2">
          <button type="button" onClick={onClose} className="btn-secondary">Cancel</button>
          <button type="submit" disabled={mut.isPending} className="btn-primary">
            {mut.isPending ? 'Saving…' : 'Save'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
