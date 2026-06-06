import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api, apiError } from '../api/client';
import PageHeader from '../components/PageHeader';
import type { DocumentListEntry } from '../types';

export default function ToBeMatchedPage() {
  const qc = useQueryClient();
  const docs = useQuery({
    queryKey: ['to-be-matched'],
    queryFn: () => api.get<DocumentListEntry[]>('/documents/baskets/to-be-matched').then((r) => r.data),
  });

  const [selectedReceiptId, setSelectedReceiptId] = useState<number | null>(null);
  const [notes, setNotes] = useState('');
  const [err, setErr] = useState<string | null>(null);

  const receipts = useMemo(
    () => (docs.data ?? []).filter((d) => d.document_type_kind === 'delivery_receipt'),
    [docs.data],
  );
  const invoices = useMemo(
    () => (docs.data ?? []).filter((d) => d.document_type_kind === 'invoice'),
    [docs.data],
  );

  const selectedReceipt = receipts.find((r) => r.id === selectedReceiptId) ?? null;

  // Suggest invoices that meet the auto-match criteria (vendor + date >= receipt date).
  // The substring-overlap check happens server-side on match; we sort suggestions to the top.
  const sortedInvoices = useMemo(() => {
    if (!selectedReceipt) return invoices;
    return [...invoices].sort((a, b) => {
      const aSuggested =
        a.vendor_id === selectedReceipt.vendor_id &&
        selectedReceipt.document_date !== null &&
        a.document_date !== null &&
        a.document_date >= selectedReceipt.document_date;
      const bSuggested =
        b.vendor_id === selectedReceipt.vendor_id &&
        selectedReceipt.document_date !== null &&
        b.document_date !== null &&
        b.document_date >= selectedReceipt.document_date;
      if (aSuggested === bSuggested) return 0;
      return aSuggested ? -1 : 1;
    });
  }, [invoices, selectedReceipt]);

  const match = useMutation({
    mutationFn: async (invoiceId: number) => {
      if (!selectedReceiptId) throw new Error('Pick a receipt first');
      await api.post('/documents/match', {
        delivery_receipt_id: selectedReceiptId,
        invoice_id: invoiceId,
        notes: notes.trim() || null,
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['to-be-matched'] });
      qc.invalidateQueries({ queryKey: ['pending-approval'] });
      qc.invalidateQueries({ queryKey: ['documents'] });
      setSelectedReceiptId(null);
      setNotes('');
    },
    onError: (e) => setErr(apiError(e)),
  });

  return (
    <div>
      <PageHeader
        title="To Be Matched"
        description="Delivery receipts and invoices waiting to be paired. Pick a receipt on the left and its matching invoice on the right — the system suggests likely pairs by vendor and date."
      />
      <div className="p-6 grid lg:grid-cols-2 gap-4">
        <div className="card overflow-hidden">
          <div className="px-4 py-2 bg-gray-50 border-b border-gray-200 text-sm font-medium">
            Delivery receipts ({receipts.length})
          </div>
          {receipts.length === 0 ? (
            <p className="p-4 text-sm text-gray-400">Nothing to match.</p>
          ) : (
            <ul>
              {receipts.map((r) => (
                <li
                  key={r.id}
                  onClick={() => { setSelectedReceiptId(r.id); setErr(null); }}
                  className={`px-4 py-2 border-b border-gray-100 cursor-pointer text-sm
                    ${selectedReceiptId === r.id ? 'bg-brand-50 border-l-4 border-l-brand-500' : 'hover:bg-gray-50'}`}
                >
                  <div className="flex justify-between">
                    <span className="font-medium">{r.vendor_name ?? '(no vendor)'}</span>
                    <span className="text-gray-500">{r.document_date ?? '—'}</span>
                  </div>
                  <div className="text-xs text-gray-500">
                    {r.original_filename}
                    {r.reference_number ? ` · ref ${r.reference_number}` : ''}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="card overflow-hidden">
          <div className="px-4 py-2 bg-gray-50 border-b border-gray-200 text-sm font-medium">
            Invoices ({invoices.length})
            {selectedReceipt && (
              <span className="ml-2 text-gray-500 font-normal">
                — suggestions for "{selectedReceipt.vendor_name}" first
              </span>
            )}
          </div>
          {!selectedReceiptId ? (
            <p className="p-4 text-sm text-gray-400">Pick a delivery receipt on the left to begin.</p>
          ) : invoices.length === 0 ? (
            <p className="p-4 text-sm text-gray-400">No unmatched invoices.</p>
          ) : (
            <>
              <div className="px-4 py-2 border-b border-gray-100">
                <input
                  className="input text-sm"
                  placeholder="Notes (optional, e.g. 'manual match: vendor names didn't quite line up')"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                />
              </div>
              {err && <div className="px-4 py-2 text-red-600 text-sm bg-red-50">{err}</div>}
              <ul>
                {sortedInvoices.map((inv) => {
                  const suggested =
                    selectedReceipt && inv.vendor_id === selectedReceipt.vendor_id &&
                    selectedReceipt.document_date !== null &&
                    inv.document_date !== null &&
                    inv.document_date >= selectedReceipt.document_date;
                  return (
                    <li key={inv.id}
                        className="px-4 py-2 border-b border-gray-100 flex justify-between items-center gap-3 text-sm">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          {suggested && (
                            <span className="badge bg-green-100 text-green-800 text-xs">suggested</span>
                          )}
                          <span className="font-medium truncate">{inv.vendor_name ?? '(no vendor)'}</span>
                          <span className="text-gray-500">· {inv.document_date ?? '—'}</span>
                        </div>
                        <div className="text-xs text-gray-500 truncate">
                          {inv.original_filename}
                          {inv.total_amount !== null ? ` · $${inv.total_amount.toFixed(2)}` : ''}
                        </div>
                      </div>
                      <button
                        className="btn-secondary text-xs"
                        onClick={() => { setErr(null); match.mutate(inv.id); }}
                        disabled={match.isPending}
                      >
                        Match
                      </button>
                    </li>
                  );
                })}
              </ul>
            </>
          )}
        </div>
      </div>
      <div className="px-6 pb-6 text-xs text-gray-500">
        Tip: if OCR missed the vendor or date on a document, you can fix it from{' '}
        <Link to="/documents" className="text-brand-700 hover:underline">Documents</Link> →
        click the document → edit fields. Once corrected, return here to match.
      </div>
    </div>
  );
}
