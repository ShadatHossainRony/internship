"use client";

import { ErrorPanel } from "@/app/ui/error-panel";

export default function FilesError({ error, retry }: { error: unknown; retry: () => void }) {
  return <ErrorPanel title="Could not load your files" error={error} retry={retry} />;
}
