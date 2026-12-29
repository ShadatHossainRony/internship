"use client";

import { useActionState, useState } from "react";
import { createUser } from "@/lib/actions";
import { Field } from "@/app/ui/field";
import { SubmitButton } from "@/app/ui/submit-button";

export function CreateUserForm() {
  const [state, formAction] = useActionState(createUser, {});
  const [showPassword, setShowPassword] = useState(false);
  const errors = state.errors ?? {};

  return (
    <form action={formAction} className="space-y-4">
      <Field label="Email" name="email" type="email" required defaultValue={state.values?.email} error={errors.email} />
      <Field
        label="Username"
        name="username"
        required
        minLength={3}
        maxLength={30}
        defaultValue={state.values?.username}
        error={errors.username}
      />
      <Field
        label="Full name"
        name="full_name"
        required
        maxLength={100}
        defaultValue={state.values?.full_name}
        error={errors.full_name}
      />
      <Field
        label="Password (15+ characters)"
        name="password"
        type={showPassword ? "text" : "password"}
        required
        minLength={15}
        maxLength={128}
        autoComplete="new-password"
        error={errors.password}
      />
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={showPassword} onChange={(e) => setShowPassword(e.target.checked)} />
        Show password
      </label>
      <SubmitButton pendingText="Creating...">Create user</SubmitButton>
      {state.message && (
        <p
          role={state.ok ? "status" : "alert"}
          className={`rounded p-3 text-sm ${state.ok ? "bg-green-50 text-green-800" : "bg-red-50 text-red-700"}`}
        >
          {state.message}
        </p>
      )}
    </form>
  );
}
