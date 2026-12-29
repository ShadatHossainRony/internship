import type { Metadata } from "next";
import { api } from "@/lib/api";
import { getCurrentUser } from "@/lib/auth";
import { LogoutButton } from "@/app/ui/logout-button";
import { UploadForm } from "@/app/ui/upload-form";

export const metadata: Metadata = { title: "My files" };

// Rendered on the server, so the time zone is fixed instead of being whatever the server uses.
const dateFormat = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "UTC",
});

function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export default async function FilesPage() {
  const me = await getCurrentUser();
  const files = await api.listFiles();

  return (
    <div className="space-y-8">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold">My files</h1>
          <p className="text-sm text-gray-600">
            Logged in as {me.username}. Only you can see these; a download link works for 15 minutes.
          </p>
        </div>
        <LogoutButton />
      </div>

      <div className="grid items-start gap-8 lg:grid-cols-[20rem_1fr]">
        <section className="rounded border p-5">
          <h2 className="mb-4 font-semibold">Upload</h2>
          <UploadForm />
        </section>

        <section>
          <h2 className="mb-3 font-semibold">Uploaded</h2>
          {files.length === 0 ? (
            <p className="text-gray-500">No files yet.</p>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="border-b text-gray-500">
                <tr>
                  <th className="py-2 font-medium">File</th>
                  <th className="py-2 font-medium">Type</th>
                  <th className="py-2 font-medium">Size</th>
                  <th className="py-2 font-medium">Uploaded</th>
                  <th className="py-2" />
                </tr>
              </thead>
              <tbody>
                {files.map((file) => (
                  <tr key={file.id} className="border-b">
                    <td className="py-3 font-medium">{file.filename}</td>
                    <td className="py-3 text-gray-500">{file.content_type}</td>
                    <td className="py-3 text-gray-500">{formatSize(file.size)}</td>
                    <td className="py-3 text-gray-500">{dateFormat.format(new Date(file.created_at))} UTC</td>
                    <td className="py-3 text-right">
                      <a href={`/files/${file.id}/download`} className="text-blue-700 hover:underline">
                        Download
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>
    </div>
  );
}
