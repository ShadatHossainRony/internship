"use client";

import { ErrorPanel } from "@/app/ui/error-panel";

export default function ProjectError(props: { error: unknown; retry: () => void }) {
  return <ErrorPanel title="This project could not be loaded" {...props} />;
}
