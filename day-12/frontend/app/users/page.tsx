import type { Metadata } from "next";
import Link from "next/link";
import { api } from "@/lib/api";
import { getCurrentUser } from "@/lib/auth";
import { CreateUserForm } from "@/app/ui/create-user-form";
import { LogoutButton } from "@/app/ui/logout-button";
import { RoleToggle } from "@/app/ui/role-toggle";

export const metadata: Metadata = { title: "Users" };

const PAGE_SIZE = 10;
const dateFormat = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "UTC" });

export default async function UsersPage({ searchParams }: PageProps<"/users">) {
  const me = await getCurrentUser();

  if (me.role !== "admin") {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">Admins only</h1>
        <p className="text-gray-600">
          You are logged in as {me.username}, a member. Only admins can manage users.
        </p>
        <p>
          <Link href="/files" className="text-blue-700 hover:underline">
            Go to your files →
          </Link>
        </p>
        <LogoutButton />
      </div>
    );
  }

  const { page } = await searchParams;
  const requested = Number(page);
  const current = Number.isSafeInteger(requested) && requested > 0 ? requested : 1;
  const rows = await api.listUsers((current - 1) * PAGE_SIZE, PAGE_SIZE + 1);
  const users = rows.slice(0, PAGE_SIZE);
  const hasNext = rows.length > PAGE_SIZE;

  return (
    <div className="space-y-8">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold">Users</h1>
          <p className="text-sm text-gray-600">Logged in as {me.username} (admin)</p>
        </div>
        <LogoutButton />
      </div>

      <div className="grid items-start gap-8 lg:grid-cols-[20rem_1fr]">
        <section className="rounded border p-5">
          <h2 className="mb-4 font-semibold">Create user</h2>
          <CreateUserForm />
        </section>

        <section>
          <h2 className="mb-3 font-semibold">All users</h2>
          {users.length === 0 ? (
            <p className="text-gray-500">No users on this page.</p>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="border-b text-gray-500">
                <tr>
                  <th className="py-2 font-medium">User</th>
                  <th className="py-2 font-medium">Email</th>
                  <th className="py-2 font-medium">Role</th>
                  <th className="py-2 font-medium">Joined</th>
                </tr>
              </thead>
              <tbody>
                {users.map((user) => (
                  <tr key={user.id} className="border-b align-top">
                    <td className="py-3">
                      <div className="font-medium">{user.username}</div>
                      <div className="text-gray-500">{user.full_name}</div>
                    </td>
                    <td className="py-3">{user.email}</td>
                    <td className="py-3">
                      <RoleToggle userId={user.id} role={user.role} isSelf={user.id === me.id} />
                    </td>
                    <td className="py-3 text-gray-500">{dateFormat.format(new Date(user.created_at))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          <nav className="mt-4 flex items-center justify-between text-sm">
            {current > 1 ? (
              <Link href={`/users?page=${current - 1}`} className="text-blue-700 hover:underline">
                ← Previous
              </Link>
            ) : (
              <span />
            )}
            <span className="text-gray-500">Page {current}</span>
            {hasNext ? (
              <Link href={`/users?page=${current + 1}`} className="text-blue-700 hover:underline">
                Next →
              </Link>
            ) : (
              <span />
            )}
          </nav>
        </section>
      </div>
    </div>
  );
}
