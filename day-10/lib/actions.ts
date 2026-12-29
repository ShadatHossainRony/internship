"use server";

import { revalidatePath } from "next/cache";
import { addTask, findProject, toggleTaskDone } from "@/lib/data";
import { log } from "@/lib/log";

export type FormState = { error?: string; title?: string };

function reject(projectId: string, title: string, error: string): FormState {
  log("warn", "task_rejected", { project: projectId, reason: error });
  return { error, title };
}

export async function createTask(
  projectId: string,
  _prev: FormState,
  formData: FormData,
): Promise<FormState> {
  const title = String(formData.get("title") ?? "").trim();
  if (title.length < 3 || title.length > 80) {
    return reject(projectId, title, "Title must be 3 to 80 characters.");
  }
  const project = findProject(projectId);
  if (!project) return reject(projectId, title, "This project no longer exists.");
  if (project.tasks.some((t) => t.title.toLowerCase() === title.toLowerCase())) {
    return reject(projectId, title, "A task with this title already exists.");
  }

  addTask(project, title);
  log("info", "task_created", { project: projectId, title });
  revalidatePath("/", "layout");
  return {};
}

export async function toggleTask(projectId: string, taskId: string) {
  const project = findProject(projectId);
  const task = project && toggleTaskDone(project, taskId);
  if (!task) throw new Error(`Task ${taskId} not found in project ${projectId}`);

  log("info", "task_toggled", { project: projectId, task: task.title, done: task.done });
  revalidatePath("/", "layout");
}
