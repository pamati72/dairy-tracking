import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import PageHeader from '../components/PageHeader';
import type { DailyMilkSummary } from '../types';

export default function Dashboard() {
  const counts = useQuery({
    queryKey: ['animal-counts'],
    queryFn: () => api.get<Record<string, number>>('/animals/count').then((r) => r.data),
  });
  const milk = useQuery({
    queryKey: ['milk-summary', 14],
    queryFn: () =>
      api.get<DailyMilkSummary[]>('/milkings/summary/daily?days=14').then((r) => r.data),
  });
  const items = useQuery({
    queryKey: ['inventory-low'],
    queryFn: () => api.get<any[]>('/inventory/items').then((r) => r.data),
  });

  const totalAnimals = counts.data
    ? Object.entries(counts.data)
        .filter(([k]) => !['sold', 'dead', 'culled'].includes(k))
        .reduce((s, [, v]) => s + v, 0)
    : 0;

  const last7 = milk.data?.slice(-7) ?? [];
  const last7Total = last7.reduce((s, d) => s + d.total_liters, 0);

  const lowStock =
    items.data?.filter(
      (i: any) => i.reorder_threshold != null && i.current_stock <= i.reorder_threshold,
    ) ?? [];

  return (
    <div>
      <PageHeader title="Dashboard" description="Today at a glance" />
      <div className="p-6 space-y-6">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <StatCard label="Active Animals" value={totalAnimals} />
          <StatCard label="Lactating" value={counts.data?.lactating ?? 0} />
          <StatCard label="Pregnant" value={counts.data?.pregnant ?? 0} />
          <StatCard
            label="Milk Last 7 Days"
            value={`${last7Total.toFixed(0)} L`}
          />
        </div>

        <div className="card p-4">
          <h2 className="font-semibold text-gray-900 mb-3">Daily Milk Production (last 14 days)</h2>
          <MilkChart data={milk.data ?? []} />
        </div>

        {lowStock.length > 0 && (
          <div className="card p-4">
            <h2 className="font-semibold text-gray-900 mb-3">Low Stock Alerts</h2>
            <div className="space-y-2">
              {lowStock.map((item: any) => (
                <div
                  key={item.id}
                  className="flex justify-between text-sm border-b border-gray-100 last:border-0 pb-2 last:pb-0"
                >
                  <span>{item.name} <span className="text-gray-400">({item.category})</span></span>
                  <span className="font-mono text-red-600">
                    {item.current_stock} / {item.reorder_threshold} {item.unit}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function StatCard({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="card p-4">
      <div className="text-xs uppercase tracking-wide text-gray-500">{label}</div>
      <div className="text-2xl font-bold text-gray-900 mt-1">{value}</div>
    </div>
  );
}

function MilkChart({ data }: { data: DailyMilkSummary[] }) {
  if (data.length === 0) return <div className="text-sm text-gray-500">No data yet.</div>;
  const max = Math.max(...data.map((d) => d.total_liters), 1);
  return (
    <div className="flex items-end gap-1 h-40">
      {data.map((d) => (
        <div key={d.milking_date} className="flex-1 flex flex-col items-center">
          <div className="text-[10px] text-gray-500 mb-1">{d.total_liters.toFixed(0)}</div>
          <div
            className="w-full bg-brand-500 rounded-t"
            style={{ height: `${(d.total_liters / max) * 100}%`, minHeight: '2px' }}
            title={`${d.milking_date}: ${d.total_liters.toFixed(1)} L`}
          />
          <div className="text-[10px] text-gray-400 mt-1 truncate w-full text-center">
            {d.milking_date.slice(5)}
          </div>
        </div>
      ))}
    </div>
  );
}
