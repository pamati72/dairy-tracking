import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api, apiError } from '../api/client';
import PageHeader from '../components/PageHeader';
import type { MatchedPair } from '../types';

export default function PaymentDuePage() {
  const qc = useQueryClient();
  const pairs = useQuery({
    queryKey: ['payment-due'],
    queryFn: () => api.get<MatchedPair[]>('/documents/baskets/payment-due').then((r) => r.data),
  });

  const totalDue = (pairs.data ?? []).reduce(
    (acc, p) => acc + (p.invoice.total_amount ?? 0),
    0,
  );

  return (
    <div>
      <PageHeader
        title="Payment Due"
        description="Approved invoices ready to be paid. Mark each as paid once the cheque clears or the bank transfer goes through."
      />
      <div className="p-6 space-y-4">
        {pairs.data && pairs.data.length > 0 && (
          <div className="card p-3 text-sm flex justify-between items-center">
            <span>{pairs.data.length} approved {pairs.data.length === 1 ? 'invoice' : 'invoices'}</span>
            <span className="font-medium">Total: ${totalDue.toFixed(2)}</span>
          </div>
        )}
        {pairs.data && pairs.data.length === 0 && (
          <div className="card p-6 text-center text-sm text-gray-500">
            Nothing due — all approved invoices have been paid.
          </div>
        )}
        {pairs.data?.map((p) => (
          <PaymentDueCard key={p.match.id} pair={p}
                          onPaid={() => {
                            qc.invalidateQueries({ queryKey: ['payment-due'] });
                            qc.invalidateQueries({ queryKey: ['documents'] });
                          }} />
        ))}
      </div>
    </div>
  );
}

function PaymentDueCard({
  pair,
  onPaid,
}: {
  pair: MatchedPair;
  onPaid: () => void;
}) {
  const [notes, setNotes] = useState('');
  const [err, setErr] = useState<string | null>(null);

  const markPaid = useMutation({
    mutationFn: async () => {
      await api.post(`/documents/matches/${pair.match.id}/mark-paid`, {
        notes: notes.trim() || null,
      });
    },
    onSuccess: () => onPaid(),
    onError: (e) => setErr(apiError(e)),
  });

  return (
    <div className="card p-4 space-y-3">
      <div className="grid sm:grid-cols-3 gap-4">
        <div>
          <div className="text-xs uppercase tracking-wide text-gray-500">Vendor</div>
          <div className="font-medium">{pair.invoice.vendor_name ?? '—'}</div>
        </div>
        <div>
          <div className="text-xs uppercase tracking-wide text-gray-500">Invoice</div>
          <Link to={`/documents/${pair.invoice.id}`} className="text-brand-700 hover:underline">
            {pair.invoice.reference_number ?? pair.invoice.original_filename}
          </Link>
          <div className="text-xs text-gray-500">{pair.invoice.document_date ?? '—'}</div>
        </div>
        <div>
          <div className="text-xs uppercase tracking-wide text-gray-500">Amount</div>
          <div className="font-medium text-lg">
            {pair.invoice.total_amount !== null
              ? `$${pair.invoice.total_amount.toFixed(2)}`
              : '—'}
          </div>
        </div>
      </div>
      <div className="text-xs text-gray-500">
        Linked receipt:{' '}
        <Link to={`/documents/${pair.delivery_receipt.id}`} className="text-brand-700 hover:underline">
          {pair.delivery_receipt.original_filename}
        </Link>
      </div>
      <input
        className="input text-sm"
        placeholder="Payment notes (optional — e.g. 'wire #4521', 'check 1029')"
        value={notes}
        onChange={(e) => setNotes(e.target.value)}
      />
      {err && <div className="text-red-600 text-sm">{err}</div>}
      <div className="flex justify-end">
        <button
          className="btn-primary"
          disabled={markPaid.isPending}
          onClick={() => { setErr(null); markPaid.mutate(); }}
        >
          {markPaid.isPending ? '…' : 'Mark paid'}
        </button>
      </div>
    </div>
  );
}
