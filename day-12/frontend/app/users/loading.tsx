export default function Loading() {
  return (
    <div aria-busy="true" className="animate-pulse space-y-6">
      <div className="h-8 w-40 rounded bg-gray-200" />
      <div className="grid gap-8 lg:grid-cols-[20rem_1fr]">
        <div className="h-96 rounded bg-gray-100" />
        <div className="space-y-3">
          {Array.from({ length: 6 }, (_, i) => (
            <div key={i} className="h-10 rounded bg-gray-100" />
          ))}
        </div>
      </div>
    </div>
  );
}
