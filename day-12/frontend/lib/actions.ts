"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import { getCurrentUser } from "@/lib/auth";
import { log } from "@/lib/log";
import { deleteToken, saveToken } from "@/lib/session";
import type { FieldErrors, Role } from "@/lib/types";

export type LoginState = { email?: string; error?: string };

export type UploadState = { ok?: boolean; message?: string };

export type CreateUserState = {
  ok?: boolean;
  message?: string;
  errors?: FieldErrors;
  values?: { email: string; username: string; full_name: string };
};

function text(formData: FormData, name: string) {
  const value = formData.get(name);
  return typeof value === "string" ? value : "";
}

export async function login(_prev: LoginState, formData: FormData): Promise<LoginState> {
  const email = text(formData, "email");
  try {
    const token = await api.login(email, text(formData, "password"));
    await saveToken(token.access_token, token.expires_in);
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    log("warn", "login_failed", { status: error.status });
    return { email, error: error.message };
  }
  redirect("/users");
}

export async function logout() {
  await deleteToken();
  redirect("/login");
}

export async function createUser(_prev: CreateUserState, formData: FormData): Promise<CreateUserState> {
  const values = {
    email: text(formData, "email"),
    username: text(formData, "username"),
    full_name: text(formData, "full_name"),
  };
  try {
    const me = await getCurrentUser();
    if (me.role !== "admin") return { values, message: "Only admins can create users." };
    const user = await api.register({ ...values, password: text(formData, "password") });
    log("info", "user_created", { user: user.id, by: me.id });
    refresh();
    return { ok: true, message: `Created ${user.username} (${user.email}).` };
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    const errors = error.status === 409 ? { email: error.message } : error.fieldErrors;
    log("warn", "user_rejected", { status: error.status, fields: Object.keys(errors) });
    return { values, errors, message: Object.keys(errors).length ? undefined : error.message };
  }
}

export async function changeRole(userId: string, role: Role): Promise<{ error?: string }> {
  if (role !== "admin" && role !== "member") return { error: "Unknown role." };
  try {
    const me = await getCurrentUser();
    if (me.role !== "admin") return { error: "Only admins can change roles." };
    await api.setRole(userId, role);
    log("info", "role_changed", { user: userId, role, by: me.id });
    refresh();
    return {};
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    return { error: error.message };
  }
}

export async function uploadFile(_prev: UploadState, formData: FormData): Promise<UploadState> {
  const file = formData.get("file");
  if (!(file instanceof File) || file.size === 0) return { message: "Choose a file first." };
  try {
    await getCurrentUser();
    const saved = await api.uploadFile(file);
    log("info", "file_uploaded", { file: saved.id, size: saved.size });
    refresh();
    return { ok: true, message: `Uploaded ${saved.filename}.` };
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    log("warn", "file_rejected", { status: error.status });
    return { message: error.message };
  }
}
