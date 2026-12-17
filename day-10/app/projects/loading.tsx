export default function ProjectsLoading() {
  return (
    <div className="animate-pulse space-y-4" aria-busy="true">
      <div className="h-8 w-40 rounded bg-gray-200" />
      <div className="h-10 w-72 rounded bg-gray-200" />
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="h-28 rounded bg-gray-200" />
        <div className="h-28 rounded bg-gray-200" />
      </div>
    </div>
  );
}
