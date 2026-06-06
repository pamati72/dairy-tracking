import { FormEvent, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, apiError } from '../api/client';
import PageHeader from '../components/PageHeader';
import Modal from '../components/Modal';
import OCRScanButton from '../components/OCRScanButton';
import type { Animal, DailyMilkSummary, Milking, Shift } from '../types';

export default function MilkingsPage() {
  const [showAdd, setShowAdd] = useState(false);
  const summary = useQuery({
    queryKey: ['milk-summary', 7],
    queryFn: () =>
      api.get<DailyMilkSummary[]>('/milkings/summary/daily?days=7').then((r) => r.data),
  });
  const entries = useQuery({
    queryKey: ['milkings'],
    queryFn: () => api.get<Milking[]>('/milkings?limit=100').then((r) => r.data),
  });

  return (
    <div>
      <PageHeader
        title="Milk Production"
        description="Record per-shift milking volumes"
        actions={<button onClick={() => setShowAdd(true)} className="btn-primary">+ Add Entry</button>}
      />
      <div className="p-6 space-y-6">
        <div>
          <h2 className="font-semibold text-gray-900 mb-3">Last 7 Days by Shift</h2>
          <div className="card overflow-hidden">
            <table className="min-w-full text-sm">
              <thead className="bg-gray-50 text-left">
                <tr>
                  <th className="px-4 py-2 font-medium">Date</th>
                  <th className="px-4 py-2 font-medium text-right">Morning</th>
                  <th className="px-4 py-2 font-medium text-right">Midday</th>
                  <th className="px-4 py-2 font-medium text-right">Evening</th>
                  <th className="px-4 py-2 font-medium text-right">Total</th>
                </tr>
              </thead>
              <tbody>
                {summary.data?.map((d) => (
                  <tr key={d.milking_date} className="border-t border-gray-100">
                    <td className="px-4 py-2">{d.milking_date}</td>
                    <td className="px-4 py-2 text-right font-mono">{d.morning_liters.toFixed(1)}</td>
                    <td className="px-4 py-2 text-right font-mono">{d.midday_liters.toFixed(1)}</td>
                    <td className="px-4 py-2 text-right font-mono">{d.evening_liters.toFixed(1)}</td>
                    <td className="px-4 py-2 text-right font-mono font-semibold">{d.total_liters.toFixed(1)} L</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div>
          <h2 className="font-semibold text-gray-900 mb-3">Recent Entries</h2>
          <div className="card overflow-hidden">
            <table className="min-w-full text-sm">
              <thead className="bg-gray-50 text-left">
                <tr>
                  <th className="px-4 py-2 font-medium">Date</th>
                  <th className="px-4 py-2 font-medium">Shift</th>
                  <th className="px-4 py-2 font-medium">Animal</th>
                  <th className="px-4 py-2 font-medium text-right">Liters</th>
                  <th className="px-4 py-2 font-medium text-right">Fat %</th>
                </tr>
              </thead>
              <tbody>
                {entries.data?.map((m) => (
                  <tr key={m.id} className="border-t border-gray-100">
                    <td className="px-4 py-2">{m.milking_date}</td>
                    <td className="px-4 py-2 capitalize">{m.shift}</td>
                    <td className="px-4 py-2 font-mono">{m.animal_id ? `#${m.animal_id}` : 'Bulk'}</td>
                    <td className="px-4 py-2 text-right font-mono">{Number(m.volume_liters).toFixed(2)}</td>
                    <td className="px-4 py-2 text-right font-mono">{m.fat_pct != null ? Number(m.fat_pct).toFixed(2) : '—'}</td>
                  </tr>
                ))}
                {entries.data?.length === 0 && (
                  <tr><td colSpan={5} className="text-center text-gray-400 py-8">No milkings yet.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
      <AddMilkingModal open={showAdd} onClose={() => setShowAdd(false)} />
    </div>
  );
}

function AddMilkingModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const animals = useQuery({
    queryKey: ['animals-lactating'],
    queryFn: () =>
      api.get<Animal[]>('/animals?limit=500').then((r) =>
        r.data.filter((a) => ['active', 'lactating'].includes(a.status) && a.sex === 'female')
      ),
    enabled: open,
  });

  const [form, setForm] = useState({
    animal_id: '', // empty means bulk
    milking_date: new Date().toISOString().slice(0, 10),
    shift: 'morning' as Shift,
    volume_liters: '',
    fat_pct: '',
    notes: '',
  });
  const [error, setError] = useState<string | null>(null);
  const [ocrScanId, setOcrScanId] = useState<number | null>(null);
  const [ocrHint, setOcrHint] = useState<string | null>(null);

  const mut = useMutation({
    mutationFn: (p: any) => api.post('/milkings', p),
    onSuccess: async (resp) => {
      if (ocrScanId && resp.data?.id) {
        try {
          const fd = new FormData();
          fd.append('entity_type', 'milking');
          fd.append('entity_id', String(resp.data.id));
          await api.post(`/ocr/scans/${ocrScanId}/link`, fd);
        } catch { /* non-fatal */ }
      }
      qc.invalidateQueries({ queryKey: ['milkings'] });
      qc.invalidateQueries({ queryKey: ['milk-summary'] });
      setOcrScanId(null);
      setOcrHint(null);
      onClose();
    },
    onError: (e) => setError(apiError(e)),
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    mut.mutate({
      animal_id: form.animal_id ? Number(form.animal_id) : null,
      milking_date: form.milking_date,
      shift: form.shift,
      volume_liters: Number(form.volume_liters),
      fat_pct: form.fat_pct ? Number(form.fat_pct) : null,
      notes: form.notes || null,
    });
  }

  function applyOCR(values: Record<string, any>, scanId: number) {
    setOcrScanId(scanId);
    let animalId = '';
    let unmatched = false;
    const tag = values.animal_tag_number;
    if (tag && animals.data) {
      const match = animals.data.find(
        (a) => a.tag_number.toLowerCase() === String(tag).toLowerCase(),
      );
      if (match) animalId = String(match.id);
      else unmatched = true;
    }
    const validShifts: Shift[] = ['morning', 'midday', 'evening'];
    setForm((prev) => ({
      ...prev,
      animal_id: animalId || prev.animal_id,
      milking_date: values.milking_date || prev.milking_date,
      shift: (validShifts.includes(values.shift) ? values.shift : prev.shift) as Shift,
      volume_liters: values.volume_liters != null ? String(values.volume_liters) : prev.volume_liters,
      fat_pct: values.fat_pct != null ? String(values.fat_pct) : prev.fat_pct,
      notes: values.notes != null ? String(values.notes) : prev.notes,
    }));
    setOcrHint(unmatched
      ? `OCR detected tag "${tag}" but no matching lactating animal exists. Leave blank for bulk entry or select manually.`
      : null);
  }

  return (
    <Modal open={open} onClose={onClose} title="Add Milk Entry">
      <form onSubmit={onSubmit} className="space-y-3">
        <div className="flex justify-end">
          <OCRScanButton
            documentType="milking"
            fieldMap={{
              animal_tag_number: 'animal_tag_number',
              milking_date: 'milking_date',
              shift: 'shift',
              volume_liters: 'volume_liters',
              fat_pct: 'fat_pct',
              notes: 'notes',
            }}
            onApply={applyOCR}
            label="📷 Scan Milking Log"
          />
        </div>
        {ocrHint && (
          <div className="bg-blue-50 border border-blue-200 text-blue-800 text-xs p-2 rounded">{ocrHint}</div>
        )}
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="label">Date *</label>
            <input type="date" required className="input" value={form.milking_date}
              onChange={(e) => setForm({ ...form, milking_date: e.target.value })} />
          </div>
          <div>
            <label className="label">Shift *</label>
            <select className="input" value={form.shift}
              onChange={(e) => setForm({ ...form, shift: e.target.value as Shift })}>
              <option value="morning">Morning</option>
              <option value="midday">Midday</option>
              <option value="evening">Evening</option>
            </select>
          </div>
        </div>
        <div>
          <label className="label">Animal (leave blank for bulk/whole-herd)</label>
          <select className="input" value={form.animal_id}
            onChange={(e) => setForm({ ...form, animal_id: e.target.value })}>
            <option value="">Bulk (whole herd)</option>
            {animals.data?.map((a) => (
              <option key={a.id} value={a.id}>
                #{a.tag_number} {a.name ? `— ${a.name}` : ''}
              </option>
            ))}
          </select>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="label">Volume (Liters) *</label>
            <input required type="number" step="0.01" min="0" className="input"
              value={form.volume_liters} onChange={(e) => setForm({ ...form, volume_liters: e.target.value })} />
          </div>
          <div>
            <label className="label">Fat %</label>
            <input type="number" step="0.01" min="0" max="100" className="input"
              value={form.fat_pct} onChange={(e) => setForm({ ...form, fat_pct: e.target.value })} />
          </div>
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
