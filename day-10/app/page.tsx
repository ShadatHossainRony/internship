import Link from "next/link";
import { getActivity, getProjects } from "@/lib/data";

export default async function DashboardPage() {
  const [projects, activity] = await Promise.all([getProjects(), getActivity()]);
  const tasks = projects.flatMap((p) => p.tasks);
  const done = tasks.filter((t) => t.done).length;
  const stats = [
    { label: "Projects", value: projects.length },
    { label: "Open tasks", value: tasks.length - done },
    { label: "Done tasks", value: done },
  ];

  return (
    <div className="space-y-8">
      <h1 className="text-2xl font-bold">Dashboard</h1>

      <dl className="grid grid-cols-3 gap-4">
        {stats.map((s) => (
          <div key={s.label} className="rounded border p-4">
            <dt className="text-sm text-gray-500">{s.label}</dt>
            <dd className="text-3xl font-semibold">{s.value}</dd>
          </div>
        ))}
      </dl>

      <section>
        <h2 className="mb-2 font-semibold">Recent activity</h2>
        {activity.length === 0 ? (
          <p className="text-gray-500">No changes yet. Add or complete a task in a project.</p>
        ) : (
          <ul className="list-disc space-y-1 pl-5">
            {activity.map((entry, i) => (
              <li key={i}>{entry}</li>
            ))}
          </ul>
        )}
      </section>

      <Link href="/projects" className="inline-block rounded bg-gray-900 px-4 py-2 text-white">
        Browse projects
      </Link>
    </div>
  );
}
