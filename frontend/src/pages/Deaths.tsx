import { FormEvent, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, apiError } from '../api/client';
import PageHeader from '../components/PageHeader';
import Modal from '../components/Modal';
import OCRScanButton from '../components/OCRScanButton';
import type { Animal, Death, DeathDisposition } from '../types';

export default function DeathsPage() {
  const [showAdd, setShowAdd] = useState(false);
  const deaths = useQuery({
    queryKey: ['deaths'],
    queryFn: () => api.get<Death[]>('/deaths').then((r) => r.data),
  });

  return (
    <div>
      <PageHeader
        title="Deaths & Culls"
        description="Record mortality events"
        actions={<button onClick={() => setShowAdd(true)} className="btn-primary">+ Record</button>}
      />
      <div className="p-6">
        <div className="card overflow-hidden">
          <table className="min-w-full text-sm">
            <thead className="bg-gray-50 text-left">
              <tr>
                <th className="px-4 py-2 font-medium">Date</th>
                <th className="px-4 py-2 font-medium">Animal ID</th>
                <th className="px-4 py-2 font-medium">Disposition</th>
                <th className="px-4 py-2 font-medium">Cause</th>
              </tr>
            </thead>
            <tbody>
              {deaths.data?.map((d) => (
                <tr key={d.id} className="border-t border-gray-100">
                  <td className="px-4 py-2">{d.death_date}</td>
                  <td className="px-4 py-2 font-mono">#{d.animal_id}</td>
                  <td className="px-4 py-2 capitalize">{d.disposition}</td>
                  <td className="px-4 py-2 text-gray-600">{d.cause || '—'}</td>
                </tr>
              ))}
              {deaths.data?.length === 0 && (
                <tr><td colSpan={4} className="text-center text-gray-400 py-8">No deaths recorded.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
      <AddDeathModal open={showAdd} onClose={() => setShowAdd(false)} />
    </div>
  );
}

function AddDeathModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const animals = useQuery({
    queryKey: ['animals-alive'],
    queryFn: () =>
      api.get<Animal[]>('/animals?limit=500').then((r) =>
        r.data.filter((a) => !['dead', 'culled', 'sold'].includes(a.status))
      ),
    enabled: open,
  });

  const [form, setForm] = useState({
    animal_id: '', death_date: new Date().toISOString().slice(0, 10),
    disposition: 'natural' as DeathDisposition, cause: '', notes: '',
  });
  const [error, setError] = useState<string | null>(null);
  const [ocrScanId, setOcrScanId] = useState<number | null>(null);
  const [ocrHint, setOcrHint] = useState<string | null>(null);

  const mut = useMutation({
    mutationFn: (payload: any) => api.post('/deaths', payload),
    onSuccess: async (resp) => {
      if (ocrScanId && resp.data?.id) {
        try {
          const fd = new FormData();
          fd.append('entity_type', 'death');
          fd.append('entity_id', String(resp.data.id));
          await api.post(`/ocr/scans/${ocrScanId}/link`, fd);
        } catch { /* non-fatal */ }
      }
      qc.invalidateQueries({ queryKey: ['deaths'] });
      qc.invalidateQueries({ queryKey: ['animals'] });
      qc.invalidateQueries({ queryKey: ['animal-counts'] });
      setOcrScanId(null);
      setOcrHint(null);
      onClose();
    },
    onError: (e) => setError(apiError(e)),
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    mut.mutate({
      animal_id: Number(form.animal_id),
      death_date: form.death_date,
      disposition: form.disposition,
      cause: form.cause || null,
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
    setForm((prev) => ({
      ...prev,
      animal_id: animalId || prev.animal_id,
      death_date: values.death_date || prev.death_date,
      disposition: (['natural', 'culled', 'accident', 'unknown'].includes(values.disposition)
        ? values.disposition
        : prev.disposition) as DeathDisposition,
      cause: values.cause != null ? String(values.cause) : prev.cause,
      notes: values.notes != null ? String(values.notes) : prev.notes,
    }));
    setOcrHint(unmatched
      ? `OCR detected animal tag "${tag}" but no matching active animal exists. Select manually.`
      : null);
  }

  return (
    <Modal open={open} onClose={onClose} title="Record Death / Cull">
      <form onSubmit={onSubmit} className="space-y-3">
        <div className="flex justify-end">
          <OCRScanButton
            documentType="death"
            fieldMap={{
              animal_tag_number: 'animal_tag_number',
              death_date: 'death_date',
              disposition: 'disposition',
              cause: 'cause',
              notes: 'notes',
            }}
            onApply={applyOCR}
            label="📷 Scan Death Record"
          />
        </div>
        {ocrHint && (
          <div className="bg-blue-50 border border-blue-200 text-blue-800 text-xs p-2 rounded">{ocrHint}</div>
        )}
        <div>
          <label className="label">Animal *</label>
          <select required className="input" value={form.animal_id}
            onChange={(e) => setForm({ ...form, animal_id: e.target.value })}>
            <option value="">Select animal…</option>
            {animals.data?.map((a) => (
              <option key={a.id} value={a.id}>
                #{a.tag_number} {a.name ? `— ${a.name}` : ''}
              </option>
            ))}
          </select>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="label">Date *</label>
            <input type="date" required className="input" value={form.death_date}
              onChange={(e) => setForm({ ...form, death_date: e.target.value })} />
          </div>
          <div>
            <label className="label">Disposition</label>
            <select className="input" value={form.disposition}
              onChange={(e) => setForm({ ...form, disposition: e.target.value as DeathDisposition })}>
              <option value="natural">Natural</option>
              <option value="culled">Culled</option>
              <option value="accident">Accident</option>
              <option value="unknown">Unknown</option>
            </select>
          </div>
        </div>
        <div>
          <label className="label">Cause</label>
          <input className="input" value={form.cause}
            onChange={(e) => setForm({ ...form, cause: e.target.value })} />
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
