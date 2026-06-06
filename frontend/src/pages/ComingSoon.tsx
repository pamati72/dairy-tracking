import PageHeader from '../components/PageHeader';

export default function ComingSoon({
  title,
  description,
}: {
  title: string;
  description?: string;
}) {
  return (
    <div>
      <PageHeader title={title} description={description} />
      <div className="p-6">
        <div className="card p-10 max-w-2xl mx-auto text-center">
          <div className="text-5xl mb-4" aria-hidden>🚧</div>
          <h2 className="text-lg font-semibold text-gray-900 mb-2">Coming soon</h2>
          <p className="text-sm text-gray-500">
            This area is on the roadmap but isn't built yet. Reach out to the team
            if it's blocking something you need.
          </p>
        </div>
      </div>
    </div>
  );
}
