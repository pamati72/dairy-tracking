import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import PageHeader from '../components/PageHeader';
import type { EventLogEntry } from '../types';

// Friendly labels for the event types the AP workflow emits. Anything else
// shows the raw event_type.
const EVENT_LABELS: Record<string, string> = {
  document_uploaded: 'Document uploaded',
  document_matched_auto: 'Auto-matched',
  document_matched_manual: 'Manually matched',
  document_fields_edited: 'Fields edited',
  match_approved: 'Match approved',
  match_rejected: 'Match rejected',
  payment_recorded: 'Payment recorded',
};

export default function EventLogPage() {
  const [eventType, setEventType] = useState<string>('');

  const events = useQuery({
    queryKey: ['events', { eventType }],
    queryFn: () => api.get<EventLogEntry[]>('/events', {
      params: eventType ? { event_type: eventType } : undefined,
    }).then((r) => r.data),
    refetchInterval: 15_000,  // poll every 15s — keeps the log fresh
  });

  return (
    <div>
      <PageHeader
        title="Event Log"
        description="Audit trail of everything that happens in the AP workflow."
      />
      <div className="p-6 space-y-4">
        <div className="flex items-center gap-2">
          <label className="text-sm text-gray-600">Filter:</label>
          <select
            className="input max-w-xs"
            value={eventType}
            onChange={(e) => setEventType(e.target.value)}
          >
            <option value="">All events</option>
            {Object.entries(EVENT_LABELS).map(([key, label]) => (
              <option key={key} value={key}>{label}</option>
            ))}
          </select>
        </div>
        <div className="card overflow-hidden">
          <table className="min-w-full text-sm">
            <thead className="bg-gray-50 text-left">
              <tr>
                <th className="px-4 py-2 font-medium">When</th>
                <th className="px-4 py-2 font-medium">Event</th>
                <th className="px-4 py-2 font-medium">Entity</th>
                <th className="px-4 py-2 font-medium">Actor</th>
                <th className="px-4 py-2 font-medium">Details</th>
              </tr>
            </thead>
            <tbody>
              {events.data?.map((e) => (
                <tr key={e.id} className="border-t border-gray-100 align-top">
                  <td className="px-4 py-2 whitespace-nowrap text-gray-600">
                    {new Date(e.occurred_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-2">
                    <span className="badge bg-gray-100 text-gray-700">
                      {EVENT_LABELS[e.event_type] ?? e.event_type}
                    </span>
                  </td>
                  <td className="px-4 py-2 font-mono text-xs text-gray-600">
                    {e.entity_type}:{e.entity_id}
                  </td>
                  <td className="px-4 py-2 text-gray-600">
                    {e.actor_email ?? <span className="text-gray-400">system</span>}
                  </td>
                  <td className="px-4 py-2 font-mono text-xs text-gray-700 max-w-md">
                    <pre className="whitespace-pre-wrap break-words">
                      {JSON.stringify(e.payload, null, 2)}
                    </pre>
                  </td>
                </tr>
              ))}
              {events.data && events.data.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-gray-400">
                    No events match this filter yet.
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
