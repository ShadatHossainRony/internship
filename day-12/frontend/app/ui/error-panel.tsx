"use client";

import { useEffect } from "react";

export function ErrorPanel({ title, error, retry }: { title: string; error: unknown; retry: () => void }) {
  const digest = error instanceof Error && "digest" in error ? String(error.digest) : undefined;

  useEffect(() => {
    console.error(`${title}:`, error);
  }, [title, error]);

  return (
    <div role="alert" className="rounded border border-red-200 bg-red-50 p-6">
      <h2 className="font-semibold text-red-800">{title}</h2>
      <p className="mt-1 text-sm text-red-700">
        Something went wrong while talking to the API. Check that the FastAPI server is running, then try again.
      </p>
      {digest && <p className="mt-1 font-mono text-xs text-red-500">Error ID: {digest}</p>}
      <button onClick={() => retry()} className="mt-4 rounded bg-red-700 px-4 py-2 text-white">
        Try again
      </button>
    </div>
  );
}
