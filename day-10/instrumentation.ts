import type { Instrumentation } from "next";
import { log } from "@/lib/log";

export function register() {
  log("info", "server_started", { runtime: process.env.NEXT_RUNTIME });
}

export const onRequestError: Instrumentation.onRequestError = (error, request, context) => {
  const err = error instanceof Error ? error : new Error(String(error));
  log("error", "request_failed", {
    digest: "digest" in err ? err.digest : undefined,
    message: err.message,
    method: request.method,
    path: request.path,
    route: context.routePath,
    type: context.routeType,
  });
};
