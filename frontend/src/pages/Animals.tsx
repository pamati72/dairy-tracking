import { FormEvent, useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, apiError } from '../api/client';
import PageHeader from '../components/PageHeader';
import Modal from '../components/Modal';
import AnimalImportModal from '../components/AnimalImportModal';
import OCRScanButton from '../components/OCRScanButton';
import StatusBadge from '../components/StatusBadge';
import type { Animal, AnimalSex, AnimalStatus } from '../types';

export default function AnimalsPage() {
  const [showAdd, setShowAdd] = useState(false);
  const [showImport, setShowImport] = useState(false);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<AnimalStatus | ''>('');

  const animals = useQuery({
    queryKey: ['animals', search, statusFilter],
    queryFn: () => {
      const params = new URLSearchParams();
      if (search) params.set('search', search);
      if (statusFilter) params.set('status', statusFilter);
      return api.get<Animal[]>(`/animals?${params}`).then((r) => r.data);
    },
  });

  return (
    <div>
      <PageHeader
        title="Animals"
        description="Master list of all animals in the herd"
        actions={
          <>
            <button onClick={() => setShowImport(true)} className="btn-secondary">
              📤 Upload File
            </button>
            <button onClick={() => setShowAdd(true)} className="btn-primary">
              + Add Animal
            </button>
          </>
        }
      />
      <div className="p-6 space-y-4">
        <div className="flex gap-3">
          <input
            placeholder="Search tag or name…"
            className="input max-w-xs"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as AnimalStatus | '')}
            className="input max-w-xs"
          >
            <option value="">All statuses</option>
            {['active', 'lactating', 'dry', 'pregnant', 'sold', 'dead', 'culled'].map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </div>

        <div className="card overflow-hidden">
          <table className="min-w-full text-sm">
            <thead className="bg-gray-50 text-left">
              <tr>
                <th className="px-4 py-2 font-medium text-gray-700">Tag</th>
                <th className="px-4 py-2 font-medium text-gray-700">Name</th>
                <th className="px-4 py-2 font-medium text-gray-700">Sex</th>
                <th className="px-4 py-2 font-medium text-gray-700">Breed</th>
                <th className="px-4 py-2 font-medium text-gray-700">DOB</th>
                <th className="px-4 py-2 font-medium text-gray-700">Status</th>
              </tr>
            </thead>
            <tbody>
              {animals.data?.map((a) => (
                <tr key={a.id} className="border-t border-gray-100 hover:bg-gray-50">
                  <td className="px-4 py-2 font-mono">
                    <Link to={`/animals/${a.id}`} className="text-brand-600 hover:underline">
                      {a.tag_number}
                    </Link>
                  </td>
                  <td className="px-4 py-2">{a.name || '—'}</td>
                  <td className="px-4 py-2 capitalize">{a.sex}</td>
                  <td className="px-4 py-2">{a.breed || '—'}</td>
                  <td className="px-4 py-2">{a.date_of_birth || '—'}</td>
                  <td className="px-4 py-2"><StatusBadge status={a.status} /></td>
                </tr>
              ))}
              {animals.data?.length === 0 && (
                <tr>
                  <td colSpan={6} className="text-center text-gray-400 py-8">
                    No animals match.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <AddAnimalModal open={showAdd} onClose={() => setShowAdd(false)} />
      <AnimalImportModal open={showImport} onClose={() => setShowImport(false)} />
    </div>
  );
}

function AddAnimalModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const [form, setForm] = useState({
    tag_number: '',
    name: '',
    sex: 'female' as AnimalSex,
    breed: '',
    date_of_birth: '',
    status: 'active' as AnimalStatus,
    acquired_on: '',
    acquired_price: '',
    acquired_from: '',
  });
  const [error, setError] = useState<string | null>(null);
  const [ocrScanId, setOcrScanId] = useState<number | null>(null);

  const mut = useMutation({
    mutationFn: (payload: any) => api.post('/animals', payload),
    onSuccess: async (resp) => {
      if (ocrScanId && resp.data?.id) {
        try {
          const fd = new FormData();
          fd.append('entity_type', 'animal');
          fd.append('entity_id', String(resp.data.id));
          await api.post(`/ocr/scans/${ocrScanId}/link`, fd);
        } catch { /* non-fatal */ }
      }
      qc.invalidateQueries({ queryKey: ['animals'] });
      qc.invalidateQueries({ queryKey: ['animal-counts'] });
      onClose();
      setOcrScanId(null);
      setForm({
        tag_number: '', name: '', sex: 'female', breed: '', date_of_birth: '',
        status: 'active', acquired_on: '', acquired_price: '', acquired_from: '',
      });
    },
    onError: (e) => setError(apiError(e)),
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const payload: any = {
      tag_number: form.tag_number,
      name: form.name || null,
      sex: form.sex,
      breed: form.breed || null,
      date_of_birth: form.date_of_birth || null,
      status: form.status,
    };
    if (form.acquired_on) {
      payload.acquired_on = form.acquired_on;
      payload.acquired_price = form.acquired_price ? Number(form.acquired_price) : null;
      payload.acquired_from = form.acquired_from || null;
    }
    mut.mutate(payload);
  }

  function applyOCR(values: Record<string, any>, scanId: number) {
    setOcrScanId(scanId);
    setForm((prev) => ({
      ...prev,
      tag_number: values.tag_number != null ? String(values.tag_number) : prev.tag_number,
      name: values.name != null ? String(values.name) : prev.name,
      sex: (values.sex === 'male' || values.sex === 'female') ? values.sex : prev.sex,
      breed: values.breed != null ? String(values.breed) : prev.breed,
      date_of_birth: values.date_of_birth || prev.date_of_birth,
      status: values.status || prev.status,
      acquired_on: values.acquired_on || prev.acquired_on,
      acquired_price: values.acquired_price != null ? String(values.acquired_price) : prev.acquired_price,
      acquired_from: values.acquired_from != null ? String(values.acquired_from) : prev.acquired_from,
    }));
  }

  return (
    <Modal open={open} onClose={onClose} title="Add Animal">
      <form onSubmit={onSubmit} className="space-y-3">
        <div className="flex justify-end">
          <OCRScanButton
            documentType="animal"
            fieldMap={{
              tag_number: 'tag_number',
              name: 'name',
              sex: 'sex',
              breed: 'breed',
              date_of_birth: 'date_of_birth',
              status: 'status',
              acquired_on: 'acquired_on',
              acquired_price: 'acquired_price',
              acquired_from: 'acquired_from',
            }}
            onApply={applyOCR}
            label="📷 Scan Animal Record"
          />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="label">Tag Number *</label>
            <input required className="input" value={form.tag_number}
              onChange={(e) => setForm({ ...form, tag_number: e.target.value })} />
          </div>
          <div>
            <label className="label">Name</label>
            <input className="input" value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </div>
          <div>
            <label className="label">Sex *</label>
            <select className="input" value={form.sex}
              onChange={(e) => setForm({ ...form, sex: e.target.value as AnimalSex })}>
              <option value="female">Female</option>
              <option value="male">Male</option>
            </select>
          </div>
          <div>
            <label className="label">Status</label>
            <select className="input" value={form.status}
              onChange={(e) => setForm({ ...form, status: e.target.value as AnimalStatus })}>
              {['active', 'lactating', 'dry', 'pregnant'].map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="label">Breed</label>
            <input className="input" value={form.breed}
              onChange={(e) => setForm({ ...form, breed: e.target.value })} />
          </div>
          <div>
            <label className="label">Date of Birth</label>
            <input type="date" className="input" value={form.date_of_birth}
              onChange={(e) => setForm({ ...form, date_of_birth: e.target.value })} />
          </div>
        </div>

        <div className="border-t pt-3 mt-3">
          <p className="text-xs text-gray-500 mb-2">If this animal was purchased (not born here):</p>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Acquired On</label>
              <input type="date" className="input" value={form.acquired_on}
                onChange={(e) => setForm({ ...form, acquired_on: e.target.value })} />
            </div>
            <div>
              <label className="label">Price</label>
              <input type="number" step="0.01" className="input" value={form.acquired_price}
                onChange={(e) => setForm({ ...form, acquired_price: e.target.value })} />
            </div>
            <div className="col-span-2">
              <label className="label">From (seller)</label>
              <input className="input" value={form.acquired_from}
                onChange={(e) => setForm({ ...form, acquired_from: e.target.value })} />
            </div>
          </div>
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
