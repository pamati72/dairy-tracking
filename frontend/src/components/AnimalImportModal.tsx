import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api, apiError } from '../api/client';
import Modal from './Modal';
import type { ImportJob, ImportPreview, ImportSyncResult } from '../types';

type Stage = 'pick' | 'preview' | 'committing' | 'done' | 'queued';

export default function AnimalImportModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [stage, setStage] = useState<Stage>('pick');
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [result, setResult] = useState<ImportSyncResult | null>(null);
  const [queuedJob, setQueuedJob] = useState<ImportJob | null>(null);
  const [error, setError] = useState<string | null>(null);

  function reset() {
    setFile(null);
    setStage('pick');
    setPreview(null);
    setResult(null);
    setQueuedJob(null);
    setError(null);
  }

  function close() {
    reset();
    onClose();
  }

  async function downloadTemplate() {
    const r = await api.get('/animals/import/template', { responseType: 'blob' });
    const url = URL.createObjectURL(r.data);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'animals_template.csv';
    a.click();
    URL.revokeObjectURL(url);
  }

  const previewMut = useMutation({
    mutationFn: async (f: File) => {
      const fd = new FormData();
      fd.append('file', f);
      const r = await api.post<ImportPreview>('/animals/import/preview', fd);
      return r.data;
    },
    onSuccess: (data) => {
      setPreview(data);
      setStage('preview');
    },
    onError: (e) => setError(apiError(e)),
  });

  const commitMut = useMutation({
    mutationFn: async (f: File) => {
      const fd = new FormData();
      fd.append('file', f);
      const r = await api.post('/animals/import/commit', fd);
      return r.data as ImportSyncResult | ImportJob;
    },
    onSuccess: (data) => {
      qc.invalidateQueries({ queryKey: ['animals'] });
      qc.invalidateQueries({ queryKey: ['animal-counts'] });
      qc.invalidateQueries({ queryKey: ['import-jobs'] });
      if ('status' in data && (data as ImportJob).status) {
        setQueuedJob(data as ImportJob);
        setStage('queued');
      } else {
        setResult(data as ImportSyncResult);
        setStage('done');
      }
    },
    onError: (e) => {
      setError(apiError(e));
      setStage('preview');
    },
  });

  function onFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    setError(null);
    const f = e.target.files?.[0];
    if (!f) return;
    setFile(f);
    previewMut.mutate(f);
  }

  function onCommit() {
    if (!file) return;
    setStage('committing');
    setError(null);
    commitMut.mutate(file);
  }

  return (
    <Modal open={open} onClose={close} title="Upload Animals (CSV or Excel)">
      {stage === 'pick' && (
        <div className="space-y-4">
          <p className="text-sm text-gray-600">
            Upload a CSV or Excel file with animal data. Required columns: <code className="bg-gray-100 px-1 rounded">tag_number</code> and{' '}
            <code className="bg-gray-100 px-1 rounded">sex</code>. Optional: name, breed,
            date_of_birth, status, acquired_on, acquired_price, acquired_from, notes.
          </p>
          <p className="text-sm text-gray-600">
            If a tag already exists in the system, that animal will be <strong>updated</strong>; otherwise a new one is <strong>created</strong>.
          </p>
          <div className="flex gap-2 items-center">
            <button onClick={downloadTemplate} className="btn-secondary">
              📥 Download CSV Template
            </button>
          </div>
          <div className="border-2 border-dashed border-gray-300 rounded-lg p-6 text-center">
            <input
              type="file"
              accept=".csv,.xlsx,.xls,text/csv,application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              onChange={onFileChange}
              className="block w-full text-sm text-gray-700 file:mr-3 file:py-2 file:px-4 file:rounded file:border-0 file:bg-brand-50 file:text-brand-700 hover:file:bg-brand-100"
            />
            {previewMut.isPending && <p className="text-sm text-gray-500 mt-3">Parsing file…</p>}
          </div>
          {error && <ErrorBox>{error}</ErrorBox>}
        </div>
      )}

      {stage === 'preview' && preview && (
        <div className="space-y-4">
          {preview.file_error ? (
            <ErrorBox>{preview.file_error}</ErrorBox>
          ) : (
            <>
              <SummaryStats preview={preview} />
              {preview.columns_unknown.length > 0 && (
                <WarnBox>
                  Unrecognized columns ignored: {preview.columns_unknown.join(', ')}
                </WarnBox>
              )}
              <OutcomeTable outcomes={preview.outcomes} />
              <div className="flex justify-between items-center pt-2 border-t">
                <button onClick={reset} className="btn-secondary">
                  ← Choose Different File
                </button>
                <button
                  onClick={onCommit}
                  disabled={preview.valid_rows === 0}
                  className="btn-primary"
                >
                  {preview.valid_rows === 0
                    ? 'Nothing to import'
                    : `Import ${preview.valid_rows} valid row${preview.valid_rows === 1 ? '' : 's'}`}
                </button>
              </div>
            </>
          )}
          {error && <ErrorBox>{error}</ErrorBox>}
        </div>
      )}

      {stage === 'committing' && (
        <div className="py-8 text-center text-gray-600">
          <div className="text-3xl mb-2">⏳</div>
          Importing…
        </div>
      )}

      {stage === 'done' && result && (
        <div className="space-y-4">
          <div className="bg-green-50 border border-green-200 rounded-md p-4">
            <h3 className="font-semibold text-green-900">Import Complete</h3>
            <div className="grid grid-cols-3 gap-4 mt-3 text-sm">
              <Stat label="Created" value={result.rows_created} color="text-green-700" />
              <Stat label="Updated" value={result.rows_updated} color="text-blue-700" />
              <Stat label="Failed" value={result.rows_failed} color="text-red-700" />
            </div>
          </div>
          {result.rows_failed > 0 && <OutcomeTable outcomes={result.outcomes.filter(o => o.action === 'error')} />}
          <div className="flex justify-end gap-2">
            <button onClick={reset} className="btn-secondary">Upload Another</button>
            <button onClick={close} className="btn-primary">Done</button>
          </div>
        </div>
      )}

      {stage === 'queued' && queuedJob && (
        <div className="space-y-4">
          <div className="bg-blue-50 border border-blue-200 rounded-md p-4">
            <h3 className="font-semibold text-blue-900">Queued for Background Processing</h3>
            <p className="text-sm text-blue-800 mt-1">
              Job <strong>#{queuedJob.id}</strong> ({queuedJob.filename}) has been queued. Track its progress in <strong>Import Jobs</strong>.
            </p>
          </div>
          <div className="flex justify-end">
            <button onClick={close} className="btn-primary">Done</button>
          </div>
        </div>
      )}
    </Modal>
  );
}

function SummaryStats({ preview }: { preview: ImportPreview }) {
  return (
    <div className="grid grid-cols-3 gap-3">
      <Stat label="Total Rows" value={preview.total_rows} color="text-gray-900" />
      <Stat label="Valid" value={preview.valid_rows} color="text-green-700" />
      <Stat label="With Errors" value={preview.rows_with_errors} color="text-red-700" />
    </div>
  );
}

function Stat({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <div className="bg-gray-50 border border-gray-200 rounded-md p-3 text-center">
      <div className="text-xs uppercase text-gray-500">{label}</div>
      <div className={`text-2xl font-bold ${color}`}>{value}</div>
    </div>
  );
}

function OutcomeTable({ outcomes }: { outcomes: any[] }) {
  if (outcomes.length === 0) return null;
  const limited = outcomes.slice(0, 100);
  const hasMore = outcomes.length > 100;
  return (
    <div className="border border-gray-200 rounded-md overflow-hidden">
      <div className="max-h-64 overflow-auto">
        <table className="min-w-full text-xs">
          <thead className="bg-gray-50 text-left sticky top-0">
            <tr>
              <th className="px-3 py-2 font-medium">Row</th>
              <th className="px-3 py-2 font-medium">Tag</th>
              <th className="px-3 py-2 font-medium">Status</th>
              <th className="px-3 py-2 font-medium">Notes</th>
            </tr>
          </thead>
          <tbody>
            {limited.map((o, i) => (
              <tr key={i} className="border-t border-gray-100">
                <td className="px-3 py-1 font-mono">{o.row_number}</td>
                <td className="px-3 py-1 font-mono">{o.tag_number || '—'}</td>
                <td className="px-3 py-1">
                  <span className={`badge ${
                    o.action === 'error' ? 'bg-red-100 text-red-800' :
                    o.action === 'create' ? 'bg-green-100 text-green-800' :
                    o.action === 'update' ? 'bg-blue-100 text-blue-800' :
                    'bg-gray-100 text-gray-800'
                  }`}>{o.action}</span>
                </td>
                <td className="px-3 py-1 text-red-700">
                  {o.errors?.join('; ') || ''}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {hasMore && <div className="bg-gray-50 px-3 py-1 text-xs text-gray-500 border-t">+{outcomes.length - 100} more rows…</div>}
    </div>
  );
}

function ErrorBox({ children }: { children: React.ReactNode }) {
  return <div className="bg-red-50 border border-red-200 text-red-800 text-sm p-3 rounded-md">{children}</div>;
}
function WarnBox({ children }: { children: React.ReactNode }) {
  return <div className="bg-yellow-50 border border-yellow-200 text-yellow-800 text-sm p-3 rounded-md">{children}</div>;
}
