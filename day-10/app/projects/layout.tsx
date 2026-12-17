import type { Metadata } from "next";
import { NavLink } from "@/app/ui/nav-link";
import { getProjects } from "@/lib/data";

export const metadata: Metadata = { title: "Projects" };

export default async function ProjectsLayout({ children }: LayoutProps<"/projects">) {
  const projects = await getProjects();

  return (
    <div className="flex gap-8">
      <aside className="w-52 shrink-0">
        <h2 className="mb-2 px-2 text-xs font-semibold text-gray-500 uppercase">Projects</h2>
        <ul className="space-y-1">
          <li>
            <NavLink href="/projects" exact>
              All projects
            </NavLink>
          </li>
          {projects.map((p) => (
            <li key={p.id}>
              <NavLink href={`/projects/${p.id}`} exact>
                {p.name} ({p.tasks.filter((t) => !t.done).length})
              </NavLink>
            </li>
          ))}
        </ul>
      </aside>
      <section className="min-w-0 flex-1">{children}</section>
    </div>
  );
}
