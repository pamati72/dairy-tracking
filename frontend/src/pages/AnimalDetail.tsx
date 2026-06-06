import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import PageHeader from '../components/PageHeader';
import StatusBadge from '../components/StatusBadge';
import type { Animal, AnimalHistoryResponse, ChangeSource } from '../types';

const sourceColors: Record<ChangeSource, string> = {
  manual: 'bg-gray-100 text-gray-800',
  import: 'bg-indigo-100 text-indigo-800',
  birth: 'bg-pink-100 text-pink-800',
  death: 'bg-red-100 text-red-800',
  sale: 'bg-green-100 text-green-800',
  purchase: 'bg-blue-100 text-blue-800',
  system: 'bg-gray-100 text-gray-800',
};

export default function AnimalDetail() {
  const { id } = useParams<{ id: string }>();
  const animalId = Number(id);
  const [tab, setTab] = useState<'details' | 'history'>('details');

  const animal = useQuery({
    queryKey: ['animal', animalId],
    queryFn: () => api.get<Animal>(`/animals/${animalId}`).then((r) => r.data),
    enabled: !!animalId,
  });

  const history = useQuery({
    queryKey: ['animal-history', animalId],
    queryFn: () => api.get<AnimalHistoryResponse>(`/animals/${animalId}/history`).then((r) => r.data),
    enabled: !!animalId && tab === 'history',
  });

  if (animal.isLoading) return <div className="p-8 text-gray-500">Loading…</div>;
  if (animal.isError || !animal.data) {
    return (
      <div>
        <PageHeader title="Animal Not Found" />
        <div className="p-6">
          <Link to="/animals" className="text-brand-600 hover:underline">← Back to Animals</Link>
        </div>
      </div>
    );
  }

  const a = animal.data;

  return (
    <div>
      <PageHeader
        title={`#${a.tag_number}${a.name ? ' — ' + a.name : ''}`}
        description={`${a.sex} • ${a.breed || 'breed not set'}`}
        actions={
          <Link to="/animals" className="btn-secondary">← Back</Link>
        }
      />
      <div className="p-6 space-y-4">
        <div className="flex gap-2 border-b border-gray-200">
          <Tab active={tab === 'details'} onClick={() => setTab('details')}>Details</Tab>
          <Tab active={tab === 'history'} onClick={() => setTab('history')}>
            History {history.data && `(${history.data.versions.length})`}
          </Tab>
        </div>

        {tab === 'details' && (
          <div className="card p-5 space-y-3">
            <Field label="Tag Number" value={a.tag_number} mono />
            <Field label="Name" value={a.name || '—'} />
            <Field label="Sex" value={a.sex} />
            <Field label="Breed" value={a.breed || '—'} />
            <Field label="Date of Birth" value={a.date_of_birth || '—'} />
            <Field label="Status" value={<StatusBadge status={a.status} />} />
            <Field label="Dam (mother)" value={a.dam_id ? `#${a.dam_id}` : '—'} />
            <Field label="Sire (father)" value={a.sire_id ? `#${a.sire_id}` : '—'} />
            {a.acquired_on && (
              <>
                <Field label="Acquired On" value={a.acquired_on} />
                <Field label="Acquired From" value={a.acquired_from || '—'} />
                <Field label="Acquired Price" value={a.acquired_price ? `$${a.acquired_price}` : '—'} />
              </>
            )}
            <Field label="Notes" value={a.notes || '—'} />
            <div className="border-t pt-3 mt-3 text-xs text-gray-500">
              Created {new Date(a.created_at).toLocaleString()} • Last updated {new Date(a.updated_at).toLocaleString()}
            </div>
          </div>
        )}

        {tab === 'history' && (
          <div className="space-y-3">
            {history.isLoading && <div className="text-gray-500">Loading history…</div>}
            {history.data && (
              <>
                <div className="card p-4 bg-brand-50 border-brand-200">
                  <div className="flex items-center justify-between">
                    <div>
                      <div className="text-xs uppercase text-brand-700 font-medium">Current Version</div>
                      <div className="font-mono text-sm mt-1">{history.data.current.tag_number} • {history.data.current.status}</div>
                    </div>
                    <div className="text-xs text-gray-500">
                      As of {new Date(history.data.current.updated_at).toLocaleString()}
                    </div>
                  </div>
                </div>

                {history.data.versions.length === 0 && (
                  <div className="card p-4 text-center text-gray-500">
                    No prior versions. This animal has never been updated since creation.
                  </div>
                )}

                {history.data.versions.map((v, idx) => {
                  const nextVersion = idx === 0
                    ? history.data!.current
                    : history.data!.versions[idx - 1];
                  return (
                    <div key={v.version} className="card p-4 space-y-2">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-gray-700">Version {v.version}</span>
                          <span className={`badge ${sourceColors[v.change_source]}`}>{v.change_source}</span>
                        </div>
                        <div className="text-xs text-gray-500">
                          {new Date(v.valid_from).toLocaleString()} → {new Date(v.valid_to).toLocaleString()}
                        </div>
                      </div>
                      <div className="text-xs text-gray-600">
                        Fields changed: {v.changed_fields.length > 0
                          ? v.changed_fields.map((f) => (
                              <code key={f} className="bg-yellow-100 text-yellow-900 px-1 mr-1 rounded">{f}</code>
                            ))
                          : <em>none</em>}
                      </div>
                      <DiffTable from={v} to={nextVersion} changedFields={v.changed_fields} />
                    </div>
                  );
                })}
              </>
            )}
          </div>
        )}
      </div>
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

function Field({ label, value, mono }: { label: string; value: React.ReactNode; mono?: boolean }) {
  return (
    <div className="grid grid-cols-3 gap-3 text-sm">
      <div className="text-gray-500 font-medium">{label}</div>
      <div className={`col-span-2 ${mono ? 'font-mono' : ''}`}>{value}</div>
    </div>
  );
}

function DiffTable({ from, to, changedFields }: { from: any; to: any; changedFields: string[] }) {
  if (changedFields.length === 0) return null;
  return (
    <table className="text-xs w-full mt-2">
      <thead>
        <tr className="text-left text-gray-500">
          <th className="py-1 font-medium">Field</th>
          <th className="py-1 font-medium">Before</th>
          <th className="py-1 font-medium">After</th>
        </tr>
      </thead>
      <tbody>
        {changedFields.map((field) => (
          <tr key={field} className="border-t border-gray-100">
            <td className="py-1 font-medium text-gray-700">{field}</td>
            <td className="py-1 text-red-700 font-mono">{formatValue(from[field])}</td>
            <td className="py-1 text-green-700 font-mono">{formatValue(to[field])}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function formatValue(v: any): string {
  if (v === null || v === undefined || v === '') return '—';
  return String(v);
}
