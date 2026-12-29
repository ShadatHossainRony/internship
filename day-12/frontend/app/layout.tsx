import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import Link from "next/link";
import { ApiStatus } from "@/app/ui/api-status";
import "./globals.css";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: { default: "User Admin", template: "%s | User Admin" },
  description: "Day 11: Next.js forms and state on top of the FastAPI user API",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col">
        <header className="border-b">
          <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-4">
            <nav className="flex items-center gap-6">
              <Link href="/users" className="text-lg font-bold">
                User Admin
              </Link>
              <Link href="/users" className="text-sm text-gray-600 hover:text-gray-900">
                Users
              </Link>
              <Link href="/files" className="text-sm text-gray-600 hover:text-gray-900">
                My files
              </Link>
            </nav>
            <ApiStatus />
          </div>
        </header>
        <main className="mx-auto w-full max-w-5xl flex-1 px-6 py-8">{children}</main>
      </body>
    </html>
  );
}
