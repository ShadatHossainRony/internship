import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { NewTaskForm } from "@/app/ui/new-task-form";
import { createTask, toggleTask } from "@/lib/actions";
import { getProject } from "@/lib/data";

const filters = ["all", "open", "done"] as const;

export default async function ProjectPage({ params, searchParams }: PageProps<"/projects/[id]">) {
  const { id } = await params;
  const { show = "all" } = await searchParams;
  if (show !== "all" && show !== "open" && show !== "done") redirect(`/projects/${id}`);

  const project = await getProject(id);
  if (!project) notFound();

  const tasks = project.tasks.filter((t) => show === "all" || t.done === (show === "done"));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">{project.name}</h1>
        <p className="text-gray-600">{project.description}</p>
      </div>

      <NewTaskForm action={createTask.bind(null, project.id)} />

      <nav className="flex gap-2">
        {filters.map((f) => (
          <Link
            key={f}
            href={f === "all" ? `/projects/${id}` : `/projects/${id}?show=${f}`}
            className={`rounded px-3 py-1 text-sm capitalize ${f === show ? "bg-gray-900 text-white" : "border"}`}
          >
            {f}
          </Link>
        ))}
      </nav>

      {tasks.length === 0 ? (
        <p className="text-gray-500">No tasks here.</p>
      ) : (
        <ul className="divide-y rounded border">
          {tasks.map((task) => (
            <li key={task.id} className="flex items-center justify-between px-4 py-3">
              <span className={task.done ? "text-gray-400 line-through" : ""}>{task.title}</span>
              <form action={toggleTask.bind(null, project.id, task.id)}>
                <button className="rounded border px-3 py-1 text-sm hover:bg-gray-100">
                  {task.done ? "Reopen" : "Done"}
                </button>
              </form>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
