import Link from "next/link";

export default function ProjectNotFound() {
  return (
    <div className="space-y-2">
      <h1 className="text-2xl font-bold">Project not found</h1>
      <p className="text-gray-600">It may have been deleted, or the link is wrong.</p>
      <Link href="/projects" className="text-blue-600 underline">
        See all projects
      </Link>
    </div>
  );
}
