"use client";

import { useActionState } from "react";
import type { FormState } from "@/lib/actions";

export function NewTaskForm({
  action,
}: {
  action: (state: FormState, formData: FormData) => Promise<FormState>;
}) {
  const [state, formAction, pending] = useActionState(action, {});

  return (
    <form action={formAction} className="space-y-2">
      <div className="flex gap-2">
        <input
          name="title"
          aria-label="Task title"
          placeholder="New task"
          defaultValue={state.title}
          required
          maxLength={80}
          className="flex-1 rounded border px-3 py-2"
        />
        <button
          disabled={pending}
          className="rounded bg-gray-900 px-4 py-2 text-white disabled:opacity-50"
        >
          {pending ? "Adding..." : "Add task"}
        </button>
      </div>
      {state.error && (
        <p aria-live="polite" className="text-sm text-red-600">
          {state.error}
        </p>
      )}
    </form>
  );
}
