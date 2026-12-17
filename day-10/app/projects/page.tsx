import Link from "next/link";
import { SearchBox } from "@/app/ui/search-box";
import { searchProjects } from "@/lib/data";

export default async function ProjectsPage({ searchParams }: PageProps<"/projects">) {
  const { q } = await searchParams;
  const query = typeof q === "string" ? q : "";
  const projects = await searchProjects(query);

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Projects</h1>
      <SearchBox />
      {projects.length === 0 ? (
        <p className="text-gray-500">No projects match &quot;{query}&quot;.</p>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2">
          {projects.map((p) => {
            const open = p.tasks.filter((t) => !t.done).length;
            return (
              <li key={p.id}>
                <Link href={`/projects/${p.id}`} className="block rounded border p-4 hover:bg-gray-50">
                  <h2 className="font-semibold">{p.name}</h2>
                  <p className="text-sm text-gray-600">{p.description}</p>
                  <p className="mt-2 text-sm">
                    {open} open, {p.tasks.length - open} done
                  </p>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
