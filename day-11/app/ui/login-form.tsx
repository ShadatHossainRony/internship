"use client";

import { useActionState } from "react";
import { login } from "@/lib/actions";
import { Field } from "@/app/ui/field";
import { SubmitButton } from "@/app/ui/submit-button";

export function LoginForm() {
  const [state, formAction] = useActionState(login, {});

  return (
    <form action={formAction} className="mt-6 space-y-4">
      <Field label="Email" name="email" type="email" required autoComplete="username" defaultValue={state.email} />
      <Field label="Password" name="password" type="password" required autoComplete="current-password" />
      {state.error && (
        <p role="alert" className="rounded bg-red-50 p-3 text-sm text-red-700">
          {state.error}
        </p>
      )}
      <SubmitButton pendingText="Logging in...">Log in</SubmitButton>
    </form>
  );
}
