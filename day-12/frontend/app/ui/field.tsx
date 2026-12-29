import type { ComponentProps } from "react";

type FieldProps = ComponentProps<"input"> & { name: string; label: string; error?: string };

export function Field({ name, label, error, ...input }: FieldProps) {
  return (
    <div>
      <label htmlFor={name} className="block text-sm font-medium">
        {label}
      </label>
      <input
        id={name}
        name={name}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${name}-error` : undefined}
        className="mt-1 w-full rounded border border-gray-300 px-3 py-2 aria-invalid:border-red-500"
        {...input}
      />
      {error && (
        <p id={`${name}-error`} className="mt-1 text-sm text-red-600">
          {error}
        </p>
      )}
    </div>
  );
}
