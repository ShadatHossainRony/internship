export type Role = "member" | "admin";

export type User = {
  id: string;
  email: string;
  username: string;
  full_name: string;
  role: Role;
  created_at: string;
  updated_at: string;
};

export type NewUser = Pick<User, "email" | "username" | "full_name"> & { password: string };

export type Token = { access_token: string; token_type: string; expires_in: number };

export type FieldErrors = Partial<Record<string, string>>;

export type FileInfo = { id: string; filename: string; content_type: string; size: number; created_at: string };

export type FileUrl = { url: string; expires_at: string };
