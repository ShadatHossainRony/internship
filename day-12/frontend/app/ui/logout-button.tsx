import { logout } from "@/lib/actions";

export function LogoutButton() {
  return (
    <form action={logout}>
      <button className="rounded border px-3 py-1.5 text-sm hover:bg-gray-50">Log out</button>
    </form>
  );
}
