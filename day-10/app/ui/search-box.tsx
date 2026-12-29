"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useTransition } from "react";

export function SearchBox() {
  const searchParams = useSearchParams();
  const pathname = usePathname();
  const router = useRouter();
  const [pending, startTransition] = useTransition();

  function search(term: string) {
    const params = new URLSearchParams(searchParams);
    if (term) params.set("q", term);
    else params.delete("q");
    startTransition(() => router.replace(`${pathname}?${params}`));
  }

  return (
    <div className="flex items-center gap-3">
      <input
        type="search"
        aria-label="Search projects"
        placeholder="Search projects..."
        defaultValue={searchParams.get("q") ?? ""}
        onChange={(e) => search(e.target.value)}
        className="w-72 rounded border px-3 py-2"
      />
      {pending && <span className="text-sm text-gray-500">Searching...</span>}
    </div>
  );
}
