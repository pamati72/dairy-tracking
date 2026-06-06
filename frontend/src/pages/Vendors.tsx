import { FormEvent, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, apiError } from '../api/client';
import PageHeader from '../components/PageHeader';
import Modal from '../components/Modal';
import type { Vendor } from '../types';

export default function VendorsPage() {
  const [editing, setEditing] = useState<Vendor | 'new' | null>(null);
  const [includeInactive, setIncludeInactive] = useState(false);

  const vendors = useQuery({
    queryKey: ['vendors', { includeInactive }],
    queryFn: () => api.get<Vendor[]>('/vendors', {
      params: { include_inactive: includeInactive },
    }).then((r) => r.data),
  });

  return (
    <div>
      <PageHeader
        title="Vendors"
        description="Suppliers used by the AP workflow. Vendors are created automatically when OCR detects a new one, and you can edit them here."
        actions={<button onClick={() => setEditing('new')} className="btn-primary">+ Vendor</button>}
      />
      <div className="p-6 space-y-4">
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={includeInactive}
            onChange={(e) => setIncludeInactive(e.target.checked)}
          />
          Show inactive
        </label>
        <div className="card overflow-hidden">
          <table className="min-w-full text-sm">
            <thead className="bg-gray-50 text-left">
              <tr>
                <th className="px-4 py-2 font-medium">Name</th>
                <th className="px-4 py-2 font-medium">Email</th>
                <th className="px-4 py-2 font-medium">Phone</th>
                <th className="px-4 py-2 font-medium">Active</th>
                <th className="px-4 py-2"></th>
              </tr>
            </thead>
            <tbody>
              {vendors.data?.map((v) => (
                <tr key={v.id} className="border-t border-gray-100">
                  <td className="px-4 py-2">{v.name}</td>
                  <td className="px-4 py-2">{v.email ?? <span className="text-gray-400">—</span>}</td>
                  <td className="px-4 py-2">{v.phone ?? <span className="text-gray-400">—</span>}</td>
                  <td className="px-4 py-2">
                    <span className={v.is_active ? 'text-green-700' : 'text-gray-400'}>
                      {v.is_active ? '✓' : '—'}
                    </span>
                  </td>
                  <td className="px-4 py-2 text-right">
                    <button onClick={() => setEditing(v)} className="text-brand-700 hover:underline">Edit</button>
                  </td>
                </tr>
              ))}
              {vendors.data && vendors.data.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-gray-400">No vendors yet.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
      {editing !== null && <VendorEditor target={editing} onClose={() => setEditing(null)} />}
    </div>
  );
}

function VendorEditor({ target, onClose }: { target: Vendor | 'new'; onClose: () => void }) {
  const isNew = target === 'new';
  const initial = isNew ? null : target;
  const qc = useQueryClient();

  const [name, setName] = useState(initial?.name ?? '');
  const [email, setEmail] = useState(initial?.email ?? '');
  const [phone, setPhone] = useState(initial?.phone ?? '');
  const [address, setAddress] = useState(initial?.address ?? '');
  const [notes, setNotes] = useState(initial?.notes ?? '');
  const [isActive, setIsActive] = useState(initial?.is_active ?? true);
  const [err, setErr] = useState<string | null>(null);

  const save = useMutation({
    mutationFn: async () => {
      const body = {
        name: name.trim(),
        email: email.trim() || null,
        phone: phone.trim() || null,
        address: address.trim() || null,
        notes: notes.trim() || null,
      };
      if (isNew) await api.post('/vendors', body);
      else await api.patch(`/vendors/${initial!.id}`, { ...body, is_active: isActive });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['vendors'] });
      onClose();
    },
    onError: (e) => setErr(apiError(e)),
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    setErr(null);
    save.mutate();
  }

  return (
    <Modal open={true} onClose={onClose} title={isNew ? 'New Vendor' : `Edit "${initial!.name}"`}>
      <form onSubmit={onSubmit} className="space-y-3">
        <div>
          <label className="label">Name</label>
          <input className="input" value={name} onChange={(e) => setName(e.target.value)} required />
        </div>
        <div>
          <label className="label">Email</label>
          <input className="input" value={email} onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div>
          <label className="label">Phone</label>
          <input className="input" value={phone} onChange={(e) => setPhone(e.target.value)} />
        </div>
        <div>
          <label className="label">Address</label>
          <input className="input" value={address} onChange={(e) => setAddress(e.target.value)} />
        </div>
        <div>
          <label className="label">Notes</label>
          <textarea className="input" rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />
        </div>
        {!isNew && (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={isActive} onChange={(e) => setIsActive(e.target.checked)} />
            Active
          </label>
        )}
        {err && <div className="text-red-600 text-sm">{err}</div>}
        <div className="flex justify-end gap-2 pt-2">
          <button type="button" onClick={onClose} className="btn-secondary">Cancel</button>
          <button type="submit" className="btn-primary" disabled={save.isPending}>
            {save.isPending ? 'Saving…' : isNew ? 'Create' : 'Save'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
