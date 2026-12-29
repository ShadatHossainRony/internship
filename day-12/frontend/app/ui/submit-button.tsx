"use client";

import type { ReactNode } from "react";
import { useFormStatus } from "react-dom";

type Props = { children: ReactNode; pendingText: string; disabled?: boolean };

export function SubmitButton({ children, pendingText, disabled }: Props) {
  const { pending } = useFormStatus();
  return (
    <button
      type="submit"
      disabled={pending || disabled}
      className="w-full rounded bg-gray-900 px-4 py-2 font-medium text-white disabled:opacity-60"
    >
      {pending ? pendingText : children}
    </button>
  );
}
