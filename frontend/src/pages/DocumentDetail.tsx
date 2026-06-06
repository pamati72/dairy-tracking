import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useParams, Link } from 'react-router-dom';
import { api, apiError } from '../api/client';
import PageHeader from '../components/PageHeader';
import type {
  DocumentRecord, DocumentStatus, Vendor,
} from '../types';

const STATUS_STYLE: Record<DocumentStatus, string> = {
  extracted: 'bg-gray-100 text-gray-700',
  matched: 'bg-amber-100 text-amber-800',
  approved: 'bg-blue-100 text-blue-800',
  paid: 'bg-green-100 text-green-800',
  rejected: 'bg-red-100 text-red-800',
};

export default function DocumentDetail() {
  const { id } = useParams();
  const docId = Number(id);
  const qc = useQueryClient();

  const doc = useQuery({
    queryKey: ['document', docId],
    queryFn: () => api.get<DocumentRecord>(`/documents/${docId}`).then((r) => r.data),
  });
  const vendors = useQuery({
    queryKey: ['vendors'],
    queryFn: () => api.get<Vendor[]>('/vendors').then((r) => r.data),
  });

  const [editVendorId, setEditVendorId] = useState<number | ''>('');
  const [editDate, setEditDate] = useState('');
  const [editRef, setEditRef] = useState('');
  const [editTotal, setEditTotal] = useState('');
  const [err, setErr] = useState<string | null>(null);

  useMemo(() => {
    if (doc.data) {
      setEditVendorId(doc.data.vendor_id ?? '');
      setEditDate(doc.data.document_date ?? '');
      setEditRef(doc.data.reference_number ?? '');
      setEditTotal(doc.data.total_amount?.toString() ?? '');
    }
  }, [doc.data?.id]);

  const saveFields = useMutation({
    mutationFn: async () => {
      if (!doc.data) return;
      const fd = new FormData();
      if (editVendorId !== '') fd.append('vendor_id', String(editVendorId));
      if (editDate) fd.append('document_date', editDate);
      if (editRef) fd.append('reference_number', editRef);
      if (editTotal) fd.append('total_amount', editTotal);
      await api.patch(`/documents/${doc.data.id}/fields`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['document', docId] });
      qc.invalidateQueries({ queryKey: ['documents'] });
    },
    onError: (e) => setErr(apiError(e)),
  });

  if (doc.isLoading) return <div className="p-8 text-gray-500">Loading…</div>;
  if (!doc.data) return <div className="p-8 text-red-600">Document not found.</div>;
  const d = doc.data;
  const editable = d.status === 'extracted';

  return (
    <div>
      <PageHeader
        title={d.original_filename}
        description={`${d.document_type_code} · uploaded ${new Date(d.uploaded_at).toLocaleString()}`}
        actions={
          <a
            href={`${api.defaults.baseURL}/documents/${d.id}/file`}
            target="_blank"
            rel="noreferrer"
            className="btn-secondary"
          >
            View File
          </a>
        }
      />
      <div className="p-6 grid lg:grid-cols-2 gap-6">
        <div className="card p-4 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="font-medium">Header fields</h3>
            <span className={`badge ${STATUS_STYLE[d.status]}`}>{d.status}</span>
          </div>
          {!editable && (
            <p className="text-xs text-gray-500">
              Read-only — document is past the EXTRACTED state. Reject the current match first if you need to edit it.
            </p>
          )}
          <div>
            <label className="label">Vendor</label>
            <select
              className="input"
              value={editVendorId}
              disabled={!editable}
              onChange={(e) => setEditVendorId(e.target.value ? Number(e.target.value) : '')}
            >
              <option value="">— none —</option>
              {vendors.data?.map((v) => (
                <option key={v.id} value={v.id}>{v.name}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="label">Document date</label>
            <input
              type="date"
              className="input"
              value={editDate}
              disabled={!editable}
              onChange={(e) => setEditDate(e.target.value)}
            />
          </div>
          <div>
            <label className="label">Reference number</label>
            <input
              className="input"
              value={editRef}
              disabled={!editable}
              onChange={(e) => setEditRef(e.target.value)}
            />
          </div>
          <div>
            <label className="label">Total amount</label>
            <input
              type="number"
              step="0.01"
              className="input"
              value={editTotal}
              disabled={!editable}
              onChange={(e) => setEditTotal(e.target.value)}
            />
          </div>
          {err && <div className="text-red-600 text-sm">{err}</div>}
          {editable && (
            <button
              className="btn-primary"
              onClick={() => { setErr(null); saveFields.mutate(); }}
              disabled={saveFields.isPending}
            >
              {saveFields.isPending ? 'Saving…' : 'Save'}
            </button>
          )}
        </div>

        <div className="card p-4 space-y-4">
          <h3 className="font-medium">OCR extraction</h3>
          <div className="text-xs text-gray-500">
            engine: <span className="font-mono">{d.engine_name}</span> · confidence:{' '}
            {(d.overall_confidence * 100).toFixed(0)}%
          </div>
          {d.warnings.length > 0 && (
            <div className="bg-amber-50 border border-amber-200 rounded p-2 text-xs text-amber-800 space-y-1">
              {d.warnings.map((w, i) => <div key={i}>• {w}</div>)}
            </div>
          )}
          <div>
            <div className="text-sm font-medium mb-1">Extracted fields</div>
            {Object.keys(d.extracted_fields).length === 0 ? (
              <p className="text-xs text-gray-500">Nothing extracted.</p>
            ) : (
              <table className="text-sm w-full">
                <tbody>
                  {Object.entries(d.extracted_fields).map(([k, v]) => (
                    <tr key={k} className="border-t border-gray-100">
                      <td className="py-1 pr-2 font-mono text-xs text-gray-600">{k}</td>
                      <td className="py-1">{String(v)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
          <div>
            <div className="text-sm font-medium mb-1">Line items</div>
            {d.line_items.length === 0 ? (
              <p className="text-xs text-gray-500">No line items detected.</p>
            ) : (
              <table className="text-sm w-full">
                <thead className="text-xs text-gray-500">
                  <tr>
                    <th className="text-left py-1">Item</th>
                    <th className="text-right py-1">Qty</th>
                    <th className="text-left py-1">Unit</th>
                    <th className="text-right py-1">Unit $</th>
                    <th className="text-right py-1">Total</th>
                  </tr>
                </thead>
                <tbody>
                  {d.line_items.map((li) => (
                    <tr key={li.id} className="border-t border-gray-100">
                      <td className="py-1">{li.item_name}</td>
                      <td className="py-1 text-right">{li.quantity ?? '—'}</td>
                      <td className="py-1">{li.unit ?? '—'}</td>
                      <td className="py-1 text-right">{li.unit_price ?? '—'}</td>
                      <td className="py-1 text-right">{li.total ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      </div>
      <div className="px-6 pb-6">
        <Link to="/documents" className="text-brand-700 hover:underline text-sm">← All documents</Link>
      </div>
    </div>
  );
}
