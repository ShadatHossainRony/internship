"use client";

import { ErrorPanel } from "@/app/ui/error-panel";

export default function UsersError({ error, retry }: { error: unknown; retry: () => void }) {
  return <ErrorPanel title="Could not load users" error={error} retry={retry} />;
}
