"use client";

import "./globals.css";

export default function GlobalError({ retry }: { error: unknown; retry: () => void }) {
  return (
    <html lang="en">
      <body className="grid min-h-screen place-items-center">
        <title>Something went wrong | Task Board</title>
        <div className="text-center">
          <h1 className="text-2xl font-bold">Task Board is unavailable</h1>
          <p className="mt-2 text-gray-600">An unexpected error stopped the whole app.</p>
          <button onClick={() => retry()} className="mt-4 rounded bg-gray-900 px-4 py-2 text-white">
            Try again
          </button>
        </div>
      </body>
    </html>
  );
}
