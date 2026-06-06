import { FormEvent, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, apiError } from '../api/client';
import PageHeader from '../components/PageHeader';
import Modal from '../components/Modal';
import OCRScanButton from '../components/OCRScanButton';
import type { Animal, Transaction, TxnDirection } from '../types';

interface Props {
  /**
   * When set, the page is locked to one direction:
   *   - filter dropdown is hidden
   *   - add-modal forces this direction and disables the toggle
   *   - OCR-extracted `direction` is ignored (prevents Textract from flipping a Sale into a Purchase)
   *
   * Routes:
   *   /sales      → locked="sale"
   *   /purchases  → locked="purchase"
   *   (no /transactions route anymore — see App.tsx)
   */
  lockedDirection?: TxnDirection;
}

export default function TransactionsPage({ lockedDirection }: Props) {
  const [showAdd, setShowAdd] = useState(false);
  // When lockedDirection is set, `direction` is fixed; otherwise it's user-toggleable.
  const [userDirection, setUserDirection] = useState<TxnDirection | ''>('');
  const direction = lockedDirection ?? userDirection;

  const txns = useQuery({
    queryKey: ['transactions', direction],
    queryFn: () => {
      const q = direction ? `?direction=${direction}` : '';
      return api.get<Transaction[]>(`/transactions${q}`).then((r) => r.data);
    },
  });

  const titles: Record<TxnDirection | '_combined', { title: string; description: string }> = {
    sale: { title: 'Sales', description: 'Animals sold to buyers' },
    purchase: { title: 'Purchases', description: 'Animals bought from sellers' },
    _combined: { title: 'Sales & Purchases', description: 'Animal buy and sell transactions' },
  };
  const meta = lockedDirection ? titles[lockedDirection] : titles._combined;

  return (
    <div>
      <PageHeader
        title={meta.title}
        description={meta.description}
        actions={<button onClick={() => setShowAdd(true)} className="btn-primary">+ Add</button>}
      />
      <div className="p-6 space-y-4">
        {/* Filter dropdown only shows when the page isn't already filtered by route. */}
        {!lockedDirection && (
          <select className="input max-w-xs" value={userDirection}
            onChange={(e) => setUserDirection(e.target.value as TxnDirection | '')}>
            <option value="">All</option>
            <option value="purchase">Purchases</option>
            <option value="sale">Sales</option>
          </select>
        )}

        <div className="card overflow-hidden">
          <table className="min-w-full text-sm">
            <thead className="bg-gray-50 text-left">
              <tr>
                <th className="px-4 py-2 font-medium">Date</th>
                {!lockedDirection && <th className="px-4 py-2 font-medium">Type</th>}
                <th className="px-4 py-2 font-medium">Animal</th>
                <th className="px-4 py-2 font-medium">
                  {lockedDirection === 'sale' ? 'Buyer'
                    : lockedDirection === 'purchase' ? 'Seller'
                    : 'Counterparty'}
                </th>
                <th className="px-4 py-2 font-medium text-right">Price</th>
              </tr>
            </thead>
            <tbody>
              {txns.data?.map((t) => (
                <tr key={t.id} className="border-t border-gray-100">
                  <td className="px-4 py-2">{t.transaction_date}</td>
                  {!lockedDirection && (
                    <td className="px-4 py-2">
                      <span className={`badge ${t.direction === 'sale' ? 'bg-green-100 text-green-800' : 'bg-blue-100 text-blue-800'}`}>
                        {t.direction}
                      </span>
                    </td>
                  )}
                  <td className="px-4 py-2 font-mono">#{t.animal_id}</td>
                  <td className="px-4 py-2">{t.counterparty}</td>
                  <td className="px-4 py-2 text-right font-mono">${Number(t.price).toFixed(2)}</td>
                </tr>
              ))}
              {txns.data?.length === 0 && (
                <tr>
                  <td colSpan={lockedDirection ? 4 : 5} className="text-center text-gray-400 py-8">
                    {lockedDirection === 'sale' ? 'No sales recorded yet.'
                      : lockedDirection === 'purchase' ? 'No purchases recorded yet.'
                      : 'No transactions yet.'}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
      <AddTxnModal
        open={showAdd}
        onClose={() => setShowAdd(false)}
        lockedDirection={lockedDirection}
      />
    </div>
  );
}

function AddTxnModal({
  open,
  onClose,
  lockedDirection,
}: {
  open: boolean;
  onClose: () => void;
  lockedDirection?: TxnDirection;
}) {
  const qc = useQueryClient();
  const animals = useQuery({
    queryKey: ['animals-all-for-txn'],
    queryFn: () => api.get<Animal[]>('/animals?limit=500').then((r) => r.data),
    enabled: open,
  });

  const [form, setForm] = useState({
    animal_id: '',
    // If locked, start with that direction; otherwise default to sale (was the prior default).
    direction: (lockedDirection ?? 'sale') as TxnDirection,
    transaction_date: new Date().toISOString().slice(0, 10),
    counterparty: '', price: '', notes: '',
  });
  const [error, setError] = useState<string | null>(null);
  const [ocrScanId, setOcrScanId] = useState<number | null>(null);
  const [ocrHint, setOcrHint] = useState<string | null>(null);

  const mut = useMutation({
    mutationFn: (p: any) => api.post('/transactions', p),
    onSuccess: async (resp) => {
      if (ocrScanId && resp.data?.id) {
        try {
          const fd = new FormData();
          fd.append('entity_type', 'transaction');
          fd.append('entity_id', String(resp.data.id));
          await api.post(`/ocr/scans/${ocrScanId}/link`, fd);
        } catch { /* non-fatal */ }
      }
      qc.invalidateQueries({ queryKey: ['transactions'] });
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
      // Belt and suspenders: even if state got mutated somehow, force the locked direction.
      direction: lockedDirection ?? form.direction,
      transaction_date: form.transaction_date,
      counterparty: form.counterparty,
      price: Number(form.price),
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
      // On a locked page, ignore whatever OCR thinks the direction is — the route is the source of truth.
      direction: lockedDirection
        ?? ((values.direction === 'sale' || values.direction === 'purchase')
          ? values.direction : prev.direction),
      transaction_date: values.transaction_date || prev.transaction_date,
      counterparty: values.counterparty != null ? String(values.counterparty) : prev.counterparty,
      price: values.price != null ? String(values.price) : prev.price,
      notes: values.notes != null ? String(values.notes) : prev.notes,
    }));
    setOcrHint(unmatched
      ? `OCR detected animal tag "${tag}" but no matching animal exists. Select manually.`
      : null);
  }

  const modalTitle = lockedDirection === 'sale' ? 'Record Sale'
    : lockedDirection === 'purchase' ? 'Record Purchase'
    : 'Add Sale or Purchase';
  const counterpartyLabel = lockedDirection === 'sale' ? 'Buyer'
    : lockedDirection === 'purchase' ? 'Seller'
    : 'Counterparty';
  const scanLabel = lockedDirection === 'sale' ? '📷 Scan Bill of Sale'
    : lockedDirection === 'purchase' ? '📷 Scan Purchase Receipt'
    : '📷 Scan Receipt / Bill of Sale';

  return (
    <Modal open={open} onClose={onClose} title={modalTitle}>
      <form onSubmit={onSubmit} className="space-y-3">
        <div className="flex justify-end">
          <OCRScanButton
            documentType="transaction"
            fieldMap={{
              animal_tag_number: 'animal_tag_number',
              direction: 'direction',
              transaction_date: 'transaction_date',
              counterparty: 'counterparty',
              price: 'price',
              notes: 'notes',
            }}
            onApply={applyOCR}
            label={scanLabel}
          />
        </div>
        {ocrHint && (
          <div className="bg-blue-50 border border-blue-200 text-blue-800 text-xs p-2 rounded">{ocrHint}</div>
        )}
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="label">Type *</label>
            <select
              className="input"
              value={form.direction}
              disabled={!!lockedDirection}
              onChange={(e) => setForm({ ...form, direction: e.target.value as TxnDirection })}
            >
              <option value="sale">Sale (we sold)</option>
              <option value="purchase">Purchase (we bought)</option>
            </select>
          </div>
          <div>
            <label className="label">Date *</label>
            <input type="date" required className="input" value={form.transaction_date}
              onChange={(e) => setForm({ ...form, transaction_date: e.target.value })} />
          </div>
        </div>
        <div>
          <label className="label">Animal *</label>
          <select required className="input" value={form.animal_id}
            onChange={(e) => setForm({ ...form, animal_id: e.target.value })}>
            <option value="">Select animal…</option>
            {animals.data?.map((a) => (
              <option key={a.id} value={a.id}>
                #{a.tag_number} {a.name ? `— ${a.name}` : ''} ({a.status})
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="label">{counterpartyLabel} *</label>
          <input required className="input"
            placeholder={`${counterpartyLabel} name`}
            value={form.counterparty} onChange={(e) => setForm({ ...form, counterparty: e.target.value })} />
        </div>
        <div>
          <label className="label">Price (USD) *</label>
          <input required type="number" step="0.01" min="0" className="input"
            value={form.price} onChange={(e) => setForm({ ...form, price: e.target.value })} />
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
