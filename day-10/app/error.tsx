"use client";

import { ErrorPanel } from "@/app/ui/error-panel";

export default function RootError(props: { error: unknown; retry: () => void }) {
  return <ErrorPanel title="This page could not be loaded" {...props} />;
}
