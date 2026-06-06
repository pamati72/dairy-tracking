import { FormEvent, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api, apiError } from '../api/client';
import PageHeader from '../components/PageHeader';
import type {
  DocumentTypeDef, DocumentListEntry, DocumentRecord, DocumentStatus, Vendor,
} from '../types';

const STATUS_STYLE: Record<DocumentStatus, string> = {
  extracted: 'bg-gray-100 text-gray-700',
  matched: 'bg-amber-100 text-amber-800',
  approved: 'bg-blue-100 text-blue-800',
  paid: 'bg-green-100 text-green-800',
  rejected: 'bg-red-100 text-red-800',
};

export default function DocumentsPage() {
  const [statusFilter, setStatusFilter] = useState<DocumentStatus | ''>('');

  const docs = useQuery({
    queryKey: ['documents', { status: statusFilter }],
    queryFn: () => api.get<DocumentListEntry[]>('/documents', {
      params: statusFilter ? { status: statusFilter } : undefined,
    }).then((r) => r.data),
  });

  return (
    <div>
      <PageHeader
        title="Documents"
        description="Upload delivery receipts, invoices, and other paperwork. OCR extracts headers and line items automatically."
        actions={<UploadButton onUploaded={() => docs.refetch()} />}
      />
      <div className="p-6 space-y-4">
        <div className="flex items-center gap-2">
          <label className="text-sm text-gray-600">Status:</label>
          <select
            className="input max-w-xs"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as DocumentStatus | '')}
          >
            <option value="">All</option>
            <option value="extracted">Extracted (awaiting match)</option>
            <option value="matched">Matched (awaiting approval)</option>
            <option value="approved">Approved (payment due)</option>
            <option value="paid">Paid</option>
            <option value="rejected">Rejected</option>
          </select>
        </div>
        <div className="card overflow-hidden">
          <table className="min-w-full text-sm">
            <thead className="bg-gray-50 text-left">
              <tr>
                <th className="px-4 py-2 font-medium">Filename</th>
                <th className="px-4 py-2 font-medium">Type</th>
                <th className="px-4 py-2 font-medium">Vendor</th>
                <th className="px-4 py-2 font-medium">Doc date</th>
                <th className="px-4 py-2 font-medium">Ref</th>
                <th className="px-4 py-2 font-medium text-right">Amount</th>
                <th className="px-4 py-2 font-medium">Status</th>
                <th className="px-4 py-2"></th>
              </tr>
            </thead>
            <tbody>
              {docs.data?.map((d) => (
                <tr key={d.id} className="border-t border-gray-100">
                  <td className="px-4 py-2">{d.original_filename}</td>
                  <td className="px-4 py-2 font-mono text-xs">{d.document_type_code}</td>
                  <td className="px-4 py-2">{d.vendor_name ?? <span className="text-gray-400">—</span>}</td>
                  <td className="px-4 py-2">{d.document_date ?? <span className="text-gray-400">—</span>}</td>
                  <td className="px-4 py-2">{d.reference_number ?? <span className="text-gray-400">—</span>}</td>
                  <td className="px-4 py-2 text-right">
                    {d.total_amount !== null
                      ? `$${d.total_amount.toFixed(2)}`
                      : <span className="text-gray-400">—</span>}
                  </td>
                  <td className="px-4 py-2">
                    <span className={`badge ${STATUS_STYLE[d.status]}`}>{d.status}</span>
                  </td>
                  <td className="px-4 py-2 text-right">
                    <Link to={`/documents/${d.id}`} className="text-brand-700 hover:underline">View</Link>
                  </td>
                </tr>
              ))}
              {docs.data && docs.data.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-4 py-6 text-center text-gray-400">
                    No documents yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function UploadButton({ onUploaded }: { onUploaded: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button onClick={() => setOpen(true)} className="btn-primary">
        ⬆ Upload Document
      </button>
      {open && <UploadModal onClose={() => setOpen(false)} onUploaded={onUploaded} />}
    </>
  );
}

function UploadModal({ onClose, onUploaded }: { onClose: () => void; onUploaded: () => void }) {
  const [docTypeId, setDocTypeId] = useState<number | ''>('');
  const [file, setFile] = useState<File | null>(null);
  const [vendorId, setVendorId] = useState<number | ''>('');
  const [docDate, setDocDate] = useState('');
  const [refNum, setRefNum] = useState('');
  const [err, setErr] = useState<string | null>(null);

  const docTypes = useQuery({
    queryKey: ['doc-types', { active: true }],
    queryFn: () => api.get<DocumentTypeDef[]>('/document-types').then((r) => r.data),
  });
  const vendors = useQuery({
    queryKey: ['vendors'],
    queryFn: () => api.get<Vendor[]>('/vendors').then((r) => r.data),
  });
  const qc = useQueryClient();

  const upload = useMutation({
    mutationFn: async () => {
      if (!file || !docTypeId) throw new Error('Document type and file are required');
      const fd = new FormData();
      fd.append('document_type_id', String(docTypeId));
      fd.append('file', file);
      if (vendorId) fd.append('vendor_id', String(vendorId));
      if (docDate) fd.append('document_date', docDate);
      if (refNum) fd.append('reference_number', refNum);
      const r = await api.post<DocumentRecord>('/documents', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      return r.data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['documents'] });
      qc.invalidateQueries({ queryKey: ['to-be-matched'] });
      qc.invalidateQueries({ queryKey: ['pending-approval'] });
      onUploaded();
      onClose();
    },
    onError: (e) => setErr(apiError(e)),
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    setErr(null);
    upload.mutate();
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="card w-full max-w-lg max-h-[90vh] overflow-auto">
        <div className="flex items-center justify-between p-4 border-b border-gray-200">
          <h2 className="text-lg font-semibold">Upload Document</h2>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600">✕</button>
        </div>
        <form onSubmit={onSubmit} className="p-4 space-y-4">
          <div>
            <label className="label">Document type</label>
            <select
              className="input"
              value={docTypeId}
              onChange={(e) => setDocTypeId(e.target.value ? Number(e.target.value) : '')}
              required
            >
              <option value="">— pick —</option>
              {docTypes.data?.map((dt) => (
                <option key={dt.id} value={dt.id}>
                  {dt.label} ({dt.kind})
                </option>
              ))}
            </select>
            {docTypes.data && docTypes.data.length === 0 && (
              <p className="text-xs text-amber-700 mt-1">
                No document types yet. <Link to="/document-types" className="underline">Create one</Link> first.
              </p>
            )}
          </div>
          <div>
            <label className="label">File (PDF or image, max 10 MB)</label>
            <input
              type="file"
              accept="application/pdf,image/*"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              required
              className="block w-full text-sm"
            />
          </div>
          <fieldset className="border border-gray-200 rounded p-3 space-y-3">
            <legend className="text-xs text-gray-500 px-2">
              Optional overrides — fill these in if OCR usually misses them
            </legend>
            <div>
              <label className="label">Vendor</label>
              <select
                className="input"
                value={vendorId}
                onChange={(e) => setVendorId(e.target.value ? Number(e.target.value) : '')}
              >
                <option value="">(auto-detect from document)</option>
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
                value={docDate}
                onChange={(e) => setDocDate(e.target.value)}
              />
            </div>
            <div>
              <label className="label">Reference number</label>
              <input
                className="input"
                value={refNum}
                onChange={(e) => setRefNum(e.target.value)}
                placeholder="e.g. PO-12345"
              />
            </div>
          </fieldset>
          {err && <div className="text-red-600 text-sm">{err}</div>}
          <div className="flex justify-end gap-2">
            <button type="button" onClick={onClose} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary" disabled={upload.isPending}>
              {upload.isPending ? 'Uploading & scanning…' : 'Upload'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
