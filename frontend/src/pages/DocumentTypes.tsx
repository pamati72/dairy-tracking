import { FormEvent, useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, apiError } from '../api/client';
import PageHeader from '../components/PageHeader';
import Modal from '../components/Modal';
import type {
  DocumentTypeDef, DocumentTypeField, DocumentTypeKind, FieldDataType,
} from '../types';

const KIND_LABELS: Record<DocumentTypeKind, string> = {
  delivery_receipt: 'Delivery receipt',
  invoice: 'Invoice',
  other: 'Other (no AP matching)',
};

export default function DocumentTypesPage() {
  const [editing, setEditing] = useState<DocumentTypeDef | 'new' | null>(null);
  const [includeInactive, setIncludeInactive] = useState(false);

  const docTypes = useQuery({
    queryKey: ['doc-types', { includeInactive }],
    queryFn: () => api
      .get<DocumentTypeDef[]>('/document-types', { params: { include_inactive: includeInactive } })
      .then((r) => r.data),
  });

  return (
    <div>
      <PageHeader
        title="Document Types"
        description="Admin catalogue: what kinds of documents can be uploaded, and the fields OCR should extract."
        actions={
          <button onClick={() => setEditing('new')} className="btn-primary">
            + New Type
          </button>
        }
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
                <th className="px-4 py-2 font-medium">Code</th>
                <th className="px-4 py-2 font-medium">Label</th>
                <th className="px-4 py-2 font-medium">Kind</th>
                <th className="px-4 py-2 font-medium">Fields</th>
                <th className="px-4 py-2 font-medium">Active</th>
                <th className="px-4 py-2"></th>
              </tr>
            </thead>
            <tbody>
              {docTypes.data?.map((dt) => (
                <tr key={dt.id} className="border-t border-gray-100">
                  <td className="px-4 py-2 font-mono text-xs">{dt.code}</td>
                  <td className="px-4 py-2">{dt.label}</td>
                  <td className="px-4 py-2">{KIND_LABELS[dt.kind]}</td>
                  <td className="px-4 py-2">{dt.fields.length}</td>
                  <td className="px-4 py-2">
                    <span className={dt.is_active ? 'text-green-700' : 'text-gray-400'}>
                      {dt.is_active ? '✓' : '—'}
                    </span>
                  </td>
                  <td className="px-4 py-2 text-right">
                    <button onClick={() => setEditing(dt)} className="text-brand-700 hover:underline">
                      Edit
                    </button>
                  </td>
                </tr>
              ))}
              {docTypes.data && docTypes.data.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-gray-400">
                    No document types yet. Click "New Type" to define one.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
      {editing !== null && (
        <DocumentTypeEditor
          target={editing}
          onClose={() => setEditing(null)}
        />
      )}
    </div>
  );
}

function emptyField(order: number): DocumentTypeField {
  return {
    field_name: '',
    data_type: 'string',
    is_required: false,
    synonyms: [],
    display_order: order,
  };
}

function DocumentTypeEditor({
  target,
  onClose,
}: {
  target: DocumentTypeDef | 'new';
  onClose: () => void;
}) {
  const isNew = target === 'new';
  const initial = isNew ? null : target;
  const qc = useQueryClient();

  const [code, setCode] = useState(initial?.code ?? '');
  const [label, setLabel] = useState(initial?.label ?? '');
  const [kind, setKind] = useState<DocumentTypeKind>(initial?.kind ?? 'other');
  const [description, setDescription] = useState(initial?.description ?? '');
  const [isActive, setIsActive] = useState(initial?.is_active ?? true);
  const [fields, setFields] = useState<DocumentTypeField[]>(initial?.fields ?? []);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => { setErr(null); }, [code, label, kind, fields]);

  const save = useMutation({
    mutationFn: async () => {
      const cleanFields = fields
        .filter((f) => f.field_name.trim())
        .map((f, i) => ({
          ...f,
          field_name: f.field_name.trim(),
          synonyms: f.synonyms.map((s) => s.trim()).filter(Boolean),
          display_order: i,
        }));
      if (isNew) {
        await api.post('/document-types', {
          code: code.trim(),
          label: label.trim(),
          kind,
          description: description.trim() || null,
          fields: cleanFields,
        });
      } else {
        // PATCH: all-or-none replace on `fields`
        await api.patch(`/document-types/${initial!.id}`, {
          label: label.trim(),
          kind,
          description: description.trim() || null,
          is_active: isActive,
          fields: cleanFields,
        });
      }
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['doc-types'] });
      onClose();
    },
    onError: (e) => setErr(apiError(e)),
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }

  function addField() {
    setFields([...fields, emptyField(fields.length)]);
  }
  function updateField(i: number, patch: Partial<DocumentTypeField>) {
    const next = [...fields];
    next[i] = { ...next[i], ...patch };
    setFields(next);
  }
  function removeField(i: number) {
    setFields(fields.filter((_, idx) => idx !== i));
  }

  return (
    <Modal
      open={true}
      onClose={onClose}
      title={isNew ? 'New Document Type' : `Edit "${initial!.label}"`}
    >
      <form onSubmit={onSubmit} className="space-y-4">
        {!isNew && (
          <div className="text-xs bg-amber-50 border border-amber-200 rounded p-2 text-amber-800">
            Saving replaces this type's field list entirely. Reordering, removing,
            or renaming fields all happen here in one save.
          </div>
        )}
        <div>
          <label className="label">Code (snake_case, immutable)</label>
          <input
            className="input font-mono"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            disabled={!isNew}
            placeholder="feed_delivery_receipt"
            pattern="^[a-z][a-z0-9_]*$"
            required
          />
        </div>
        <div>
          <label className="label">Label</label>
          <input
            className="input"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="Feed Delivery Receipt"
            required
          />
        </div>
        <div>
          <label className="label">Kind</label>
          <select
            className="input"
            value={kind}
            onChange={(e) => setKind(e.target.value as DocumentTypeKind)}
          >
            <option value="delivery_receipt">Delivery receipt</option>
            <option value="invoice">Invoice</option>
            <option value="other">Other (no AP matching)</option>
          </select>
          <p className="text-xs text-gray-500 mt-1">
            Receipts and invoices flow through the AP work baskets; "other" types are
            extracted and stored for the audit trail but aren't matched.
          </p>
        </div>
        <div>
          <label className="label">Description (optional)</label>
          <textarea
            className="input"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            rows={2}
          />
        </div>
        {!isNew && (
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={isActive}
              onChange={(e) => setIsActive(e.target.checked)}
            />
            Active (uploadable)
          </label>
        )}

        <div>
          <div className="flex items-center justify-between mb-2">
            <span className="label mb-0">Extraction fields</span>
            <button type="button" onClick={addField} className="text-brand-700 text-sm hover:underline">
              + Add field
            </button>
          </div>
          {fields.length === 0 && (
            <p className="text-xs text-gray-500">
              No fields defined. OCR will still run and store the raw text, but no
              key/value pairs will be extracted. Add fields for headers like
              "lot number", "delivery date", etc.
            </p>
          )}
          <div className="space-y-2">
            {fields.map((f, i) => (
              <div key={i} className="border border-gray-200 rounded p-2 grid grid-cols-12 gap-2 items-start">
                <input
                  className="input col-span-4 text-sm"
                  placeholder="field_name"
                  value={f.field_name}
                  onChange={(e) => updateField(i, { field_name: e.target.value })}
                  pattern="^[a-z][a-z0-9_]*$"
                />
                <select
                  className="input col-span-2 text-sm"
                  value={f.data_type}
                  onChange={(e) => updateField(i, { data_type: e.target.value as FieldDataType })}
                >
                  <option value="string">string</option>
                  <option value="number">number</option>
                  <option value="date">date</option>
                  <option value="bool">bool</option>
                </select>
                <input
                  className="input col-span-5 text-sm"
                  placeholder="synonyms, comma-separated (e.g. lot, lot#, batch)"
                  value={f.synonyms.join(', ')}
                  onChange={(e) =>
                    updateField(i, {
                      synonyms: e.target.value.split(',').map((s) => s.trim()).filter(Boolean),
                    })
                  }
                />
                <button type="button"
                  onClick={() => removeField(i)}
                  className="col-span-1 text-red-600 hover:text-red-700"
                  aria-label="Remove field"
                >
                  ✕
                </button>
                <label className="col-span-12 flex items-center gap-2 text-xs text-gray-600 pl-1">
                  <input
                    type="checkbox"
                    checked={f.is_required}
                    onChange={(e) => updateField(i, { is_required: e.target.checked })}
                  />
                  Required (warn on upload if missing)
                </label>
              </div>
            ))}
          </div>
        </div>

        {err && <div className="text-red-600 text-sm">{err}</div>}

        <div className="flex justify-end gap-2 pt-2">
          <button type="button" onClick={onClose} className="btn-secondary">
            Cancel
          </button>
          <button type="submit" className="btn-primary" disabled={save.isPending}>
            {save.isPending ? 'Saving…' : isNew ? 'Create' : 'Save'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
