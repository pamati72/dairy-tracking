import { FormEvent, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, apiError } from '../api/client';
import PageHeader from '../components/PageHeader';
import Modal from '../components/Modal';
import OCRScanButton from '../components/OCRScanButton';
import type { Animal, AnimalSex, Birth } from '../types';

export default function BirthsPage() {
  const [showAdd, setShowAdd] = useState(false);
  const births = useQuery({
    queryKey: ['births'],
    queryFn: () => api.get<Birth[]>('/births').then((r) => r.data),
  });

  return (
    <div>
      <PageHeader
        title="Births"
        description="Record newborn calves — automatically creates the calf record"
        actions={<button onClick={() => setShowAdd(true)} className="btn-primary">+ Record Birth</button>}
      />
      <div className="p-6">
        <div className="card overflow-hidden">
          <table className="min-w-full text-sm">
            <thead className="bg-gray-50 text-left">
              <tr>
                <th className="px-4 py-2 font-medium">Date</th>
                <th className="px-4 py-2 font-medium">Calf ID</th>
                <th className="px-4 py-2 font-medium">Dam ID</th>
                <th className="px-4 py-2 font-medium">Alive</th>
                <th className="px-4 py-2 font-medium">Notes</th>
              </tr>
            </thead>
            <tbody>
              {births.data?.map((b) => (
                <tr key={b.id} className="border-t border-gray-100">
                  <td className="px-4 py-2">{b.birth_date}</td>
                  <td className="px-4 py-2 font-mono">#{b.calf_id}</td>
                  <td className="px-4 py-2 font-mono">#{b.dam_id}</td>
                  <td className="px-4 py-2">{b.alive_at_birth ? '✓' : '✗'}</td>
                  <td className="px-4 py-2 text-gray-600">{b.notes || '—'}</td>
                </tr>
              ))}
              {births.data?.length === 0 && (
                <tr><td colSpan={5} className="text-center text-gray-400 py-8">No births recorded yet.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
      <AddBirthModal open={showAdd} onClose={() => setShowAdd(false)} />
    </div>
  );
}

function AddBirthModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const dams = useQuery({
    queryKey: ['animals-female'],
    queryFn: () => api.get<Animal[]>('/animals?limit=500').then((r) => r.data.filter((a) => a.sex === 'female')),
    enabled: open,
  });

  const [form, setForm] = useState({
    dam_id: '', sire_id: '', birth_date: new Date().toISOString().slice(0, 10),
    alive_at_birth: true, calf_tag_number: '', calf_name: '',
    calf_sex: 'female' as AnimalSex, calf_breed: '', notes: '',
  });
  const [error, setError] = useState<string | null>(null);
  const [ocrScanId, setOcrScanId] = useState<number | null>(null);
  const [ocrHint, setOcrHint] = useState<string | null>(null);

  const mut = useMutation({
    mutationFn: (payload: any) => api.post('/births', payload),
    onSuccess: async (resp) => {
      if (ocrScanId && resp.data?.id) {
        try {
          const fd = new FormData();
          fd.append('entity_type', 'birth');
          fd.append('entity_id', String(resp.data.id));
          await api.post(`/ocr/scans/${ocrScanId}/link`, fd);
        } catch { /* non-fatal */ }
      }
      qc.invalidateQueries({ queryKey: ['births'] });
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
      dam_id: Number(form.dam_id),
      sire_id: form.sire_id ? Number(form.sire_id) : null,
      birth_date: form.birth_date,
      alive_at_birth: form.alive_at_birth,
      calf_tag_number: form.calf_tag_number,
      calf_name: form.calf_name || null,
      calf_sex: form.calf_sex,
      calf_breed: form.calf_breed || null,
      notes: form.notes || null,
    });
  }

  function applyOCR(values: Record<string, any>, scanId: number) {
    setOcrScanId(scanId);
    // Try to match dam tag_number to an existing female animal
    let damId = '';
    let damUnmatched = false;
    const damTag = values.dam_tag_number;
    if (damTag && dams.data) {
      const match = dams.data.find(
        (a) => a.tag_number.toLowerCase() === String(damTag).toLowerCase(),
      );
      if (match) damId = String(match.id);
      else damUnmatched = true;
    }
    setForm((prev) => ({
      ...prev,
      dam_id: damId || prev.dam_id,
      birth_date: values.birth_date || prev.birth_date,
      alive_at_birth: typeof values.alive_at_birth === 'boolean' ? values.alive_at_birth : prev.alive_at_birth,
      calf_tag_number: values.calf_tag_number != null ? String(values.calf_tag_number) : prev.calf_tag_number,
      calf_name: values.calf_name != null ? String(values.calf_name) : prev.calf_name,
      calf_sex: (values.calf_sex === 'male' || values.calf_sex === 'female') ? values.calf_sex : prev.calf_sex,
      calf_breed: values.calf_breed != null ? String(values.calf_breed) : prev.calf_breed,
      notes: values.notes != null ? String(values.notes) : prev.notes,
    }));
    setOcrHint(damUnmatched
      ? `OCR detected dam tag "${damTag}" but no matching female animal exists. Select the dam manually.`
      : null);
  }

  return (
    <Modal open={open} onClose={onClose} title="Record Birth">
      <form onSubmit={onSubmit} className="space-y-3">
        <div className="flex justify-end">
          <OCRScanButton
            documentType="birth"
            fieldMap={{
              calf_tag_number: 'calf_tag_number',
              calf_name: 'calf_name',
              calf_sex: 'calf_sex',
              calf_breed: 'calf_breed',
              dam_tag_number: 'dam_tag_number',
              birth_date: 'birth_date',
              alive_at_birth: 'alive_at_birth',
              notes: 'notes',
            }}
            onApply={applyOCR}
            label="📷 Scan Birth Record"
          />
        </div>
        {ocrHint && (
          <div className="bg-blue-50 border border-blue-200 text-blue-800 text-xs p-2 rounded">{ocrHint}</div>
        )}
        <div>
          <label className="label">Dam (mother) *</label>
          <select required className="input" value={form.dam_id}
            onChange={(e) => setForm({ ...form, dam_id: e.target.value })}>
            <option value="">Select dam…</option>
            {dams.data?.map((a) => (
              <option key={a.id} value={a.id}>
                #{a.tag_number} {a.name ? `— ${a.name}` : ''}
              </option>
            ))}
          </select>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="label">Birth Date *</label>
            <input type="date" required className="input" value={form.birth_date}
              onChange={(e) => setForm({ ...form, birth_date: e.target.value })} />
          </div>
          <div className="flex items-end">
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={form.alive_at_birth}
                onChange={(e) => setForm({ ...form, alive_at_birth: e.target.checked })} />
              Alive at birth
            </label>
          </div>
          <div>
            <label className="label">Calf Tag Number *</label>
            <input required className="input" value={form.calf_tag_number}
              onChange={(e) => setForm({ ...form, calf_tag_number: e.target.value })} />
          </div>
          <div>
            <label className="label">Calf Name</label>
            <input className="input" value={form.calf_name}
              onChange={(e) => setForm({ ...form, calf_name: e.target.value })} />
          </div>
          <div>
            <label className="label">Calf Sex *</label>
            <select className="input" value={form.calf_sex}
              onChange={(e) => setForm({ ...form, calf_sex: e.target.value as AnimalSex })}>
              <option value="female">Female</option>
              <option value="male">Male</option>
            </select>
          </div>
          <div>
            <label className="label">Calf Breed</label>
            <input className="input" value={form.calf_breed}
              onChange={(e) => setForm({ ...form, calf_breed: e.target.value })} />
          </div>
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
