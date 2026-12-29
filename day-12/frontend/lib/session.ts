import "server-only";
import { cookies } from "next/headers";

const COOKIE = "session";

export async function getToken() {
  return (await cookies()).get(COOKIE)?.value;
}

export async function saveToken(token: string, maxAge: number) {
  (await cookies()).set(COOKIE, token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge,
  });
}

export async function deleteToken() {
  (await cookies()).delete(COOKIE);
}
