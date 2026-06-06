import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api, apiError } from '../api/client';
import PageHeader from '../components/PageHeader';
import type { MatchedPair, DocumentListEntry } from '../types';

export default function PendingApprovalPage() {
  const qc = useQueryClient();
  const pairs = useQuery({
    queryKey: ['pending-approval'],
    queryFn: () => api.get<MatchedPair[]>('/documents/baskets/pending-approval').then((r) => r.data),
  });

  return (
    <div>
      <PageHeader
        title="Pending Approval"
        description="Matched delivery receipts and invoices waiting for owner, manager, or accountant sign-off."
      />
      <div className="p-6 space-y-4">
        {pairs.data && pairs.data.length === 0 && (
          <div className="card p-6 text-center text-sm text-gray-500">
            All caught up — nothing pending approval.
          </div>
        )}
        {pairs.data?.map((p) => (
          <PendingPairCard key={p.match.id} pair={p}
                           onResolved={() => {
                             qc.invalidateQueries({ queryKey: ['pending-approval'] });
                             qc.invalidateQueries({ queryKey: ['payment-due'] });
                             qc.invalidateQueries({ queryKey: ['to-be-matched'] });
                             qc.invalidateQueries({ queryKey: ['documents'] });
                           }} />
        ))}
      </div>
    </div>
  );
}

function DocSummary({ d, label }: { d: DocumentListEntry; label: string }) {
  return (
    <div>
      <div className="text-xs uppercase tracking-wide text-gray-500 mb-1">{label}</div>
      <div className="font-medium">
        <Link to={`/documents/${d.id}`} className="hover:underline">{d.original_filename}</Link>
      </div>
      <div className="text-sm text-gray-600 mt-1 space-y-0.5">
        <div>Vendor: {d.vendor_name ?? '—'}</div>
        <div>Date: {d.document_date ?? '—'}</div>
        {d.reference_number && <div>Ref: {d.reference_number}</div>}
        {d.total_amount !== null && <div>Amount: ${d.total_amount.toFixed(2)}</div>}
        <div className="text-xs text-gray-400">
          OCR confidence: {(d.overall_confidence * 100).toFixed(0)}%
        </div>
      </div>
    </div>
  );
}

function PendingPairCard({
  pair,
  onResolved,
}: {
  pair: MatchedPair;
  onResolved: () => void;
}) {
  const [notes, setNotes] = useState('');
  const [err, setErr] = useState<string | null>(null);

  const decide = useMutation({
    mutationFn: async (action: 'approved' | 'rejected') => {
      await api.post(`/documents/matches/${pair.match.id}/decide`, {
        action,
        notes: notes.trim() || null,
      });
    },
    onSuccess: () => onResolved(),
    onError: (e) => setErr(apiError(e)),
  });

  return (
    <div className="card p-4 space-y-3">
      <div className="flex items-center justify-between text-xs text-gray-500">
        <div>
          Match #{pair.match.id} ·{' '}
          <span className={`badge ${pair.match.match_type === 'auto' ? 'bg-green-100 text-green-800' : 'bg-amber-100 text-amber-800'}`}>
            {pair.match.match_type}
          </span>{' '}
          · matched {new Date(pair.match.matched_at).toLocaleString()}
        </div>
        {pair.match.notes && <div className="italic">"{pair.match.notes}"</div>}
      </div>
      <div className="grid sm:grid-cols-2 gap-4">
        <DocSummary d={pair.delivery_receipt} label="Delivery receipt" />
        <DocSummary d={pair.invoice} label="Invoice" />
      </div>
      <div>
        <textarea
          className="input text-sm"
          rows={2}
          placeholder="Notes (optional — e.g. 'price matches PO', 'quantities short, follow up')"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
        />
      </div>
      {err && <div className="text-red-600 text-sm">{err}</div>}
      <div className="flex justify-end gap-2">
        <button
          className="btn-secondary text-red-700 border-red-300 hover:bg-red-50"
          disabled={decide.isPending}
          onClick={() => { setErr(null); decide.mutate('rejected'); }}
        >
          {decide.isPending ? '…' : 'Reject'}
        </button>
        <button
          className="btn-primary"
          disabled={decide.isPending}
          onClick={() => { setErr(null); decide.mutate('approved'); }}
        >
          {decide.isPending ? '…' : 'Approve for payment'}
        </button>
      </div>
    </div>
  );
}
