export default function ProjectLoading() {
  return (
    <div className="animate-pulse space-y-6" aria-busy="true">
      <div className="h-8 w-56 rounded bg-gray-200" />
      <div className="h-10 rounded bg-gray-200" />
      <div className="space-y-2">
        <div className="h-12 rounded bg-gray-200" />
        <div className="h-12 rounded bg-gray-200" />
        <div className="h-12 rounded bg-gray-200" />
      </div>
    </div>
  );
}
