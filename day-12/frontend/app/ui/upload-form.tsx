"use client";

import { useActionState, useState } from "react";
import { uploadFile } from "@/lib/actions";
import { SubmitButton } from "@/app/ui/submit-button";

const MAX_BYTES = 5 * 1024 * 1024;
const ACCEPT = ".png,.jpg,.jpeg,.pdf,.txt,image/png,image/jpeg,application/pdf,text/plain";

export function UploadForm() {
  const [state, formAction] = useActionState(uploadFile, {});
  const [tooBig, setTooBig] = useState(false);

  return (
    <form action={formAction} className="space-y-4">
      <div>
        <label htmlFor="file" className="block text-sm font-medium">
          File (PNG, JPEG, PDF or text, up to 5 MB)
        </label>
        <input
          id="file"
          name="file"
          type="file"
          required
          accept={ACCEPT}
          onChange={(e) => setTooBig((e.target.files?.[0]?.size ?? 0) > MAX_BYTES)}
          aria-invalid={tooBig ? true : undefined}
          aria-describedby={tooBig ? "file-error" : undefined}
          className="mt-1 block w-full text-sm"
        />
        {tooBig && (
          <p id="file-error" className="mt-1 text-sm text-red-600">
            This file is larger than 5 MB.
          </p>
        )}
      </div>
      <SubmitButton pendingText="Uploading..." disabled={tooBig}>
        Upload
      </SubmitButton>
      {state.message && (
        <p
          role={state.ok ? "status" : "alert"}
          className={`rounded p-3 text-sm ${state.ok ? "bg-green-50 text-green-800" : "bg-red-50 text-red-700"}`}
        >
          {state.message}
        </p>
      )}
    </form>
  );
}
