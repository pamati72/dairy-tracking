import { useState } from 'react';
import { api, apiError } from '../api/client';
import Modal from './Modal';
import type { OCRDocumentType, OCRField, OCRResult } from '../types';

/**
 * Reusable OCR scanner.
 *
 * Drop this into any form to add OCR. Example:
 *
 *   <OCRScanButton
 *     documentType="inventory_delivery"
 *     fieldMap={{
 *       item_name: 'item_id_hint',  // we look up the item by name
 *       quantity: 'quantity',
 *       unit: 'unit',
 *       unit_cost: 'unit_cost',
 *       movement_date: 'movement_date',
 *       source_or_destination: 'source_or_destination',
 *       reference: 'reference',
 *     }}
 *     onApply={(values, scanId) => {
 *       setForm({...form, ...values});
 *       setOcrScanId(scanId);
 *     }}
 *   />
 *
 * After the user saves the form, call POST /ocr/scans/{scanId}/link to associate
 * the scan with the new entity.
 */
export default function OCRScanButton({
  documentType,
  fieldMap,
  onApply,
  label = '📷 Scan Document',
  className = 'btn-secondary',
}: {
  documentType: OCRDocumentType;
  fieldMap: Record<string, string>;
  onApply: (values: Record<string, any>, scanId: number, lowConfidenceFields: string[]) => void;
  label?: string;
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className={className}>
        {label}
      </button>
      {open && (
        <OCRScanModal
          documentType={documentType}
          fieldMap={fieldMap}
          onApply={(values, scanId, lowConf) => {
            onApply(values, scanId, lowConf);
            setOpen(false);
          }}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}

function OCRScanModal({
  documentType,
  fieldMap,
  onApply,
  onClose,
}: {
  documentType: OCRDocumentType;
  fieldMap: Record<string, string>;
  onApply: (values: Record<string, any>, scanId: number, lowConfidenceFields: string[]) => void;
  onClose: () => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [scanning, setScanning] = useState(false);
  const [result, setResult] = useState<OCRResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  // User can override/confirm values before applying
  const [editedValues, setEditedValues] = useState<Record<string, any>>({});
  // Track which low-confidence fields the user has confirmed
  const [confirmed, setConfirmed] = useState<Set<string>>(new Set());

  async function runScan(f: File) {
    setScanning(true);
    setError(null);
    setResult(null);
    setEditedValues({});
    setConfirmed(new Set());
    try {
      const fd = new FormData();
      fd.append('document_type', documentType);
      fd.append('file', f);
      const r = await api.post<OCRResult>('/ocr/scan', fd);
      setResult(r.data);
      // Seed edited values with extracted values
      const initial: Record<string, any> = {};
      for (const fld of r.data.fields) {
        initial[fld.field_name] = fld.value;
      }
      setEditedValues(initial);
    } catch (e) {
      setError(apiError(e));
    } finally {
      setScanning(false);
    }
  }

  function onFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    if (f) {
      setFile(f);
      runScan(f);
    }
  }

  function applyToForm() {
    if (!result) return;
    // Map OCR field names to form field names, using current edited values
    const formValues: Record<string, any> = {};
    const lowConfidenceFields: string[] = [];
    for (const f of result.fields) {
      const targetField = fieldMap[f.field_name];
      if (!targetField) continue;  // not mapped to a form field
      formValues[targetField] = editedValues[f.field_name] ?? f.value;
      if (f.low_confidence) lowConfidenceFields.push(targetField);
    }
    onApply(formValues, result.scan_id, lowConfidenceFields);
  }

  // Block "Apply" until every low-confidence field has been confirmed (or edited)
  const lowConfFields = result?.fields.filter((f) => f.low_confidence && fieldMap[f.field_name]) ?? [];
  const unconfirmedLowConf = lowConfFields.filter(
    (f) => !confirmed.has(f.field_name) && editedValues[f.field_name] === f.value,
  );

  return (
    <Modal open={true} onClose={onClose} title="Scan Document">
      <div className="space-y-4">
        {!result && (
          <>
            <p className="text-sm text-gray-600">
              Upload a photo or PDF of the document. We'll extract the fields and you can review them before filling in the form.
            </p>
            <div className="border-2 border-dashed border-gray-300 rounded-lg p-6 text-center">
              <input
                type="file"
                accept="image/*,application/pdf"
                onChange={onFileChange}
                disabled={scanning}
                className="block w-full text-sm text-gray-700 file:mr-3 file:py-2 file:px-4 file:rounded file:border-0 file:bg-brand-50 file:text-brand-700 hover:file:bg-brand-100"
              />
              {scanning && <p className="text-sm text-gray-500 mt-3">Running OCR…</p>}
            </div>
            {error && <ErrorBox>{error}</ErrorBox>}
          </>
        )}

        {result && (
          <>
            {result.warnings.length > 0 && (
              <WarnBox>
                {result.warnings.map((w, i) => <div key={i}>{w}</div>)}
              </WarnBox>
            )}

            <div className="flex justify-between items-center text-sm">
              <div>
                Engine: <strong>{result.engine_name}</strong>
                {' '}• Overall confidence:{' '}
                <span className={result.overall_confidence < 0.80 ? 'text-red-700 font-semibold' : 'text-green-700 font-semibold'}>
                  {(result.overall_confidence * 100).toFixed(0)}%
                </span>
              </div>
              <button onClick={() => { setResult(null); setFile(null); }} className="text-brand-600 hover:underline text-sm">
                Re-scan
              </button>
            </div>

            <div className="border border-gray-200 rounded-md overflow-hidden">
              <table className="min-w-full text-sm">
                <thead className="bg-gray-50 text-left">
                  <tr>
                    <th className="px-3 py-2 font-medium">Field</th>
                    <th className="px-3 py-2 font-medium">Value</th>
                    <th className="px-3 py-2 font-medium">Confidence</th>
                  </tr>
                </thead>
                <tbody>
                  {result.fields.map((f) => {
                    const mapped = !!fieldMap[f.field_name];
                    const value = editedValues[f.field_name] ?? f.value;
                    const userEdited = value !== f.value;
                    const isConfirmed = confirmed.has(f.field_name) || userEdited;
                    return (
                      <tr key={f.field_name} className={`border-t border-gray-100 ${!mapped ? 'opacity-50' : ''}`}>
                        <td className="px-3 py-2 font-medium">
                          {f.field_name}
                          {!mapped && <span className="text-xs text-gray-400 ml-1">(not used)</span>}
                        </td>
                        <td className="px-3 py-2">
                          <input
                            type="text"
                            value={value == null ? '' : String(value)}
                            onChange={(e) => setEditedValues({ ...editedValues, [f.field_name]: e.target.value })}
                            disabled={!mapped}
                            className={`w-full px-2 py-1 text-sm border rounded ${
                              f.low_confidence && !isConfirmed ? 'border-red-400 bg-red-50' : 'border-gray-300'
                            }`}
                          />
                        </td>
                        <td className="px-3 py-2">
                          <ConfidenceBadge field={f} />
                          {f.low_confidence && mapped && !isConfirmed && (
                            <button
                              type="button"
                              onClick={() => setConfirmed(new Set([...confirmed, f.field_name]))}
                              className="ml-2 text-xs text-brand-600 hover:underline"
                            >
                              Confirm
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {unconfirmedLowConf.length > 0 && (
              <WarnBox>
                {unconfirmedLowConf.length} low-confidence field{unconfirmedLowConf.length === 1 ? '' : 's'} need
                {unconfirmedLowConf.length === 1 ? 's' : ''} to be confirmed or edited before applying.
              </WarnBox>
            )}

            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={onClose} className="btn-secondary">Cancel</button>
              <button
                type="button"
                onClick={applyToForm}
                disabled={unconfirmedLowConf.length > 0}
                className="btn-primary"
              >
                Apply to Form
              </button>
            </div>

            <details className="text-xs text-gray-500 mt-2">
              <summary className="cursor-pointer hover:text-gray-700">Show raw OCR text</summary>
              <pre className="mt-2 p-2 bg-gray-50 rounded border overflow-x-auto whitespace-pre-wrap">{result.raw_text}</pre>
            </details>
          </>
        )}
      </div>
    </Modal>
  );
}

function ConfidenceBadge({ field }: { field: OCRField }) {
  const pct = (field.confidence * 100).toFixed(0);
  if (field.low_confidence) {
    return <span className="badge bg-red-100 text-red-800">{pct}% — needs confirm</span>;
  }
  if (field.confidence >= 0.95) {
    return <span className="badge bg-green-100 text-green-800">{pct}%</span>;
  }
  return <span className="badge bg-yellow-100 text-yellow-800">{pct}%</span>;
}

function ErrorBox({ children }: { children: React.ReactNode }) {
  return <div className="bg-red-50 border border-red-200 text-red-800 text-sm p-3 rounded-md">{children}</div>;
}
function WarnBox({ children }: { children: React.ReactNode }) {
  return <div className="bg-yellow-50 border border-yellow-200 text-yellow-800 text-sm p-3 rounded-md">{children}</div>;
}
