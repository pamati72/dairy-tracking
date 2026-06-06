import type { AnimalStatus } from '../types';

const colors: Record<AnimalStatus, string> = {
  active: 'bg-blue-100 text-blue-800',
  lactating: 'bg-green-100 text-green-800',
  dry: 'bg-yellow-100 text-yellow-800',
  pregnant: 'bg-purple-100 text-purple-800',
  sold: 'bg-gray-100 text-gray-800',
  dead: 'bg-red-100 text-red-800',
  culled: 'bg-red-100 text-red-800',
};

export default function StatusBadge({ status }: { status: AnimalStatus }) {
  return <span className={`badge ${colors[status]}`}>{status}</span>;
}
