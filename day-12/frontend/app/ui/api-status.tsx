"use client";

import { useEffect, useState } from "react";

const HEALTH_URL = `${process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"}/health`;

export function ApiStatus() {
  const [online, setOnline] = useState<boolean | null>(null);

  useEffect(() => {
    let active = true;
    async function check() {
      try {
        const response = await fetch(HEALTH_URL, { cache: "no-store" });
        if (active) setOnline(response.ok);
      } catch {
        if (active) setOnline(false);
      }
    }
    check();
    const timer = setInterval(check, 10_000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  const label = online === null ? "checking" : online ? "online" : "offline";
  const color = online === null ? "bg-gray-400" : online ? "bg-green-500" : "bg-red-500";

  return (
    <span className="flex items-center gap-2 text-sm text-gray-600">
      <span className={`size-2 rounded-full ${color}`} />
      API {label}
    </span>
  );
}
