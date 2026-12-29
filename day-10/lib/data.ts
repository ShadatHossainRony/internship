import "server-only";

export type Task = { id: string; title: string; done: boolean };
export type Project = {
  id: string;
  name: string;
  description: string;
  flaky?: boolean;
  tasks: Task[];
};
type Store = { projects: Project[]; activity: string[]; legacyLoads: number };

const task = (title: string, done = false): Task => ({
  id: crypto.randomUUID(),
  title,
  done,
});

function seed(): Store {
  return {
    projects: [
      {
        id: "website",
        name: "Website redesign",
        description: "New landing page and pricing page.",
        tasks: [task("Pick a colour palette", true), task("Build the pricing page"), task("Write the FAQ")],
      },
      {
        id: "mobile-app",
        name: "Mobile app",
        description: "First release for iOS and Android.",
        tasks: [task("Set up push notifications"), task("Take store screenshots")],
      },
      {
        id: "legacy-import",
        name: "Legacy import",
        description: "Data from the old system. Its API fails every other request.",
        flaky: true,
        tasks: [task("Map old user ids", true)],
      },
    ],
    activity: [],
    legacyLoads: 0,
  };
}

// Kept on globalThis so hot reloads and separate route bundles share one copy.
const g = globalThis as typeof globalThis & { store?: Store };
const store = (g.store ??= seed());

const delay = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export async function getProjects() {
  return store.projects;
}

export async function searchProjects(query: string) {
  await delay(500);
  const q = query.trim().toLowerCase();
  return store.projects.filter((p) => `${p.name} ${p.description}`.toLowerCase().includes(q));
}

export async function getProject(id: string) {
  await delay(700);
  const project = store.projects.find((p) => p.id === id);
  if (project?.flaky && ++store.legacyLoads % 2 === 1) {
    throw new Error(`Legacy API timed out while loading "${id}"`);
  }
  return project;
}

export function findProject(id: string) {
  return store.projects.find((p) => p.id === id);
}

export async function getActivity() {
  return store.activity.slice(0, 5);
}

export function addTask(project: Project, title: string) {
  project.tasks.push(task(title));
  store.activity.unshift(`Added "${title}" to ${project.name}`);
}

export function toggleTaskDone(project: Project, taskId: string) {
  const found = project.tasks.find((t) => t.id === taskId);
  if (!found) return undefined;
  found.done = !found.done;
  store.activity.unshift(`${found.done ? "Completed" : "Reopened"} "${found.title}" in ${project.name}`);
  return found;
}
