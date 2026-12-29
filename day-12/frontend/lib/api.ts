import "server-only";
import { log } from "@/lib/log";
import { getToken } from "@/lib/session";
import type { FieldErrors, FileInfo, FileUrl, NewUser, Role, Token, User } from "@/lib/types";

const BASE_URL = `${process.env.API_URL ?? "http://localhost:8000"}/api/v1`;
const JSON_HEADERS = { "Content-Type": "application/json" };

export class ApiError extends Error {
  status: number;
  fieldErrors: FieldErrors;

  constructor(status: number, message: string, fieldErrors: FieldErrors = {}) {
    super(message);
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

type ValidationIssue = { loc: (string | number)[]; msg: string };

function toApiError(status: number, detail: unknown) {
  if (Array.isArray(detail)) {
    const fieldErrors: FieldErrors = {};
    for (const issue of detail as ValidationIssue[]) {
      fieldErrors[String(issue.loc.at(-1))] ??= issue.msg;
    }
    return new ApiError(status, "Please fix the highlighted fields.", fieldErrors);
  }
  return new ApiError(status, typeof detail === "string" ? detail : `The API answered ${status}.`);
}

async function request<T>(path: string, init: RequestInit = {}, timeoutMs = 5000): Promise<T> {
  const method = init.method ?? "GET";
  const token = await getToken();
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let response: Response;
  try {
    response = await fetch(BASE_URL + path, {
      ...init,
      headers,
      cache: "no-store",
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch (error) {
    const timedOut = error instanceof Error && error.name === "TimeoutError";
    log("error", "api_unreachable", { method, path, timedOut });
    throw new ApiError(503, timedOut ? "The API took too long to answer." : "The API is not reachable.");
  }

  const body = await response.json().catch(() => null);
  if (!response.ok) {
    log(response.status >= 500 ? "error" : "warn", "api_failed", { method, path, status: response.status });
    throw toApiError(response.status, body?.detail);
  }
  return body as T;
}

export const api = {
  login: (email: string, password: string) =>
    request<Token>("/auth/login", {
      method: "POST",
      body: new URLSearchParams({ username: email, password }),
    }),
  register: (user: NewUser) =>
    request<User>("/auth/register", { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(user) }),
  me: () => request<User>("/users/me"),
  listUsers: (skip: number, limit: number) => request<User[]>(`/users?skip=${skip}&limit=${limit}`),
  setRole: (userId: string, role: Role) =>
    request<User>(`/users/${encodeURIComponent(userId)}/role`, {
      method: "PATCH",
      headers: JSON_HEADERS,
      body: JSON.stringify({ role }),
    }),
  listFiles: () => request<FileInfo[]>("/files"),
  uploadFile: (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<FileInfo>("/files", { method: "POST", body }, 30_000);
  },
  fileUrl: (fileId: string) => request<FileUrl>(`/files/${encodeURIComponent(fileId)}/url`),
};
