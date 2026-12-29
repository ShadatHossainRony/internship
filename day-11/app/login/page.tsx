import type { Metadata } from "next";
import { LoginForm } from "@/app/ui/login-form";

export const metadata: Metadata = { title: "Log in" };

export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  const { expired } = await searchParams;

  return (
    <div className="mx-auto max-w-sm">
      <h1 className="text-2xl font-bold">Log in</h1>
      <p className="mt-1 text-sm text-gray-600">Use an admin account of the FastAPI backend.</p>
      {expired && (
        <p role="status" className="mt-4 rounded bg-amber-50 p-3 text-sm text-amber-800">
          Your session has expired. Please log in again.
        </p>
      )}
      <LoginForm />
    </div>
  );
}
