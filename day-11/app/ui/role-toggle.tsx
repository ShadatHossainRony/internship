"use client";

import { useOptimistic, useState, useTransition } from "react";
import { changeRole } from "@/lib/actions";
import type { Role } from "@/lib/types";

export function RoleToggle({ userId, role, isSelf }: { userId: string; role: Role; isSelf: boolean }) {
  const [optimisticRole, setOptimisticRole] = useOptimistic(role);
  const [isPending, startTransition] = useTransition();
  const [error, setError] = useState("");
  const next: Role = optimisticRole === "admin" ? "member" : "admin";

  function toggle() {
    setError("");
    startTransition(async () => {
      setOptimisticRole(next);
      const result = await changeRole(userId, next);
      if (result.error) setError(result.error);
    });
  }

  return (
    <div className="flex flex-wrap items-center gap-3">
      <span
        className={`rounded px-2 py-0.5 text-xs font-medium ${
          optimisticRole === "admin" ? "bg-purple-100 text-purple-800" : "bg-gray-100 text-gray-700"
        } ${isPending ? "opacity-60" : ""}`}
      >
        {optimisticRole}
      </span>
      {isSelf ? (
        <span className="text-xs text-gray-500">you</span>
      ) : (
        <button onClick={toggle} disabled={isPending} className="text-sm text-blue-700 hover:underline disabled:text-gray-400">
          Make {next}
        </button>
      )}
      {error && (
        <span role="alert" className="text-sm text-red-600">
          {error}
        </span>
      )}
    </div>
  );
}
