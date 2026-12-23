import "server-only";
import { redirect } from "next/navigation";
import { cache } from "react";
import { api, ApiError } from "@/lib/api";
import { getToken } from "@/lib/session";

export const getCurrentUser = cache(async () => {
  if (!(await getToken())) redirect("/login");
  try {
    return await api.me();
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) redirect("/login?expired=1");
    throw error;
  }
});
