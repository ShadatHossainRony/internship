import Link from "next/link";

export default function NotFound() {
  return (
    <div className="space-y-2">
      <h1 className="text-2xl font-bold">Page not found</h1>
      <p className="text-gray-600">There is nothing at this address.</p>
      <Link href="/" className="text-blue-600 underline">
        Back to the dashboard
      </Link>
    </div>
  );
}
