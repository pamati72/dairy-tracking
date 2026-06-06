import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { api } from '../api/client';
import PageHeader from '../components/PageHeader';
import Modal from '../components/Modal';
import type { ImportJob, ImportJobStatus } from '../types';

const statusColor: Record<ImportJobStatus, string> = {
  pending: 'bg-gray-100 text-gray-800',
  running: 'bg-blue-100 text-blue-800',
  completed: 'bg-green-100 text-green-800',
  failed: 'bg-red-100 text-red-800',
};

export default function ImportJobsPage() {
  const [detailJob, setDetailJob] = useState<ImportJob | null>(null);

  const jobs = useQuery({
    queryKey: ['import-jobs'],
    queryFn: () => api.get<ImportJob[]>('/animals/import/jobs').then((r) => r.data),
    refetchInterval: (q) => {
      // Auto-refresh every 2s if any job is active
      const data = q.state.data;
      const hasActive = data?.some(
        (j) => j.status === 'pending' || j.status === 'running',
      );
      return hasActive ? 2000 : false;
    },
  });

  return (
    <div>
      <PageHeader
        title="Import Jobs"
        description="Background-processed file uploads"
      />
      <div className="p-6">
        <div className="card overflow-hidden">
          <table className="min-w-full text-sm">
            <thead className="bg-gray-50 text-left">
              <tr>
                <th className="px-4 py-2 font-medium">#</th>
                <th className="px-4 py-2 font-medium">File</th>
                <th className="px-4 py-2 font-medium">Type</th>
                <th className="px-4 py-2 font-medium">Status</th>
                <th className="px-4 py-2 font-medium text-right">Created</th>
                <th className="px-4 py-2 font-medium text-right">Updated</th>
                <th className="px-4 py-2 font-medium text-right">Failed</th>
                <th className="px-4 py-2 font-medium">Queued</th>
                <th className="px-4 py-2 font-medium"></th>
              </tr>
            </thead>
            <tbody>
              {jobs.data?.map((j) => (
                <tr key={j.id} className="border-t border-gray-100">
                  <td className="px-4 py-2 font-mono">#{j.id}</td>
                  <td className="px-4 py-2 max-w-xs truncate" title={j.filename}>{j.filename}</td>
                  <td className="px-4 py-2 capitalize">{j.job_type}</td>
                  <td className="px-4 py-2">
                    <span className={`badge ${statusColor[j.status]}`}>{j.status}</span>
                  </td>
                  <td className="px-4 py-2 text-right font-mono">{j.rows_created}</td>
                  <td className="px-4 py-2 text-right font-mono">{j.rows_updated}</td>
                  <td className="px-4 py-2 text-right font-mono">{j.rows_failed}</td>
                  <td className="px-4 py-2 text-gray-500 text-xs">
                    {new Date(j.created_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-2">
                    <button
                      onClick={() => setDetailJob(j)}
                      className="text-brand-600 hover:underline text-xs"
                    >
                      Details
                    </button>
                  </td>
                </tr>
              ))}
              {jobs.data?.length === 0 && (
                <tr>
                  <td colSpan={9} className="text-center text-gray-400 py-8">
                    No import jobs yet. Large files (over 500 rows) will queue here.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <JobDetailModal job={detailJob} onClose={() => setDetailJob(null)} />
    </div>
  );
}

function JobDetailModal({ job, onClose }: { job: ImportJob | null; onClose: () => void }) {
  if (!job) return null;
  const result = job.result;
  return (
    <Modal open={!!job} onClose={onClose} title={`Job #${job.id} — ${job.filename}`}>
      <div className="space-y-3">
        <div className="grid grid-cols-2 gap-3 text-sm">
          <div><strong>Status:</strong> <span className={`badge ${statusColor[job.status]}`}>{job.status}</span></div>
          <div><strong>Type:</strong> {job.job_type}</div>
          <div><strong>Created:</strong> {new Date(job.created_at).toLocaleString()}</div>
          <div><strong>Finished:</strong> {job.finished_at ? new Date(job.finished_at).toLocaleString() : '—'}</div>
        </div>
        <div className="grid grid-cols-4 gap-3 text-sm">
          <Stat label="Total" value={job.total_rows ?? '—'} />
          <Stat label="Created" value={job.rows_created} color="text-green-700" />
          <Stat label="Updated" value={job.rows_updated} color="text-blue-700" />
          <Stat label="Failed" value={job.rows_failed} color="text-red-700" />
        </div>
        {job.error_message && (
          <div className="bg-red-50 border border-red-200 text-red-800 text-sm p-3 rounded-md">
            <strong>Error:</strong> {job.error_message}
          </div>
        )}
        {result && result.outcomes && result.outcomes.filter((o) => o.action === 'error').length > 0 && (
          <div>
            <h4 className="font-medium mb-2">Failed Rows</h4>
            <div className="border border-gray-200 rounded-md overflow-hidden">
              <div className="max-h-64 overflow-auto">
                <table className="min-w-full text-xs">
                  <thead className="bg-gray-50 text-left sticky top-0">
                    <tr>
                      <th className="px-3 py-2 font-medium">Row</th>
                      <th className="px-3 py-2 font-medium">Tag</th>
                      <th className="px-3 py-2 font-medium">Errors</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.outcomes
                      .filter((o) => o.action === 'error')
                      .slice(0, 200)
                      .map((o, i) => (
                        <tr key={i} className="border-t border-gray-100">
                          <td className="px-3 py-1 font-mono">{o.row_number}</td>
                          <td className="px-3 py-1 font-mono">{o.tag_number || '—'}</td>
                          <td className="px-3 py-1 text-red-700">{o.errors?.join('; ')}</td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}
        <div className="flex justify-end pt-2">
          <button onClick={onClose} className="btn-primary">Close</button>
        </div>
      </div>
    </Modal>
  );
}

function Stat({ label, value, color = 'text-gray-900' }: { label: string; value: any; color?: string }) {
  return (
    <div className="bg-gray-50 border border-gray-200 rounded-md p-2 text-center">
      <div className="text-xs uppercase text-gray-500">{label}</div>
      <div className={`text-xl font-bold ${color}`}>{value}</div>
    </div>
  );
}
