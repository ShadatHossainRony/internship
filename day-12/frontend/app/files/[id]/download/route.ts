import { NextResponse } from "next/server";
import { api, ApiError } from "@/lib/api";

// A new signed URL for every click, so its 15 minutes start when the user asks for the file.
export async function GET(request: Request, ctx: RouteContext<"/files/[id]/download">) {
  const { id } = await ctx.params;
  try {
    const { url } = await api.fileUrl(id);
    return NextResponse.redirect(url);
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    if (error.status === 401) return NextResponse.redirect(new URL("/login?expired=1", request.url));
    return new NextResponse(error.message, { status: error.status });
  }
}
