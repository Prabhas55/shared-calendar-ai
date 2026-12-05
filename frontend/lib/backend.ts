import { getServerSession } from "next-auth";
import { NextResponse } from "next/server";
import { authOptions } from "./auth";

/** Server-side proxy: the backend key never reaches the browser. */
export async function proxy(method: string, path: string, body?: unknown) {
  const session = await getServerSession(authOptions);
  const user = (session?.user as any)?.displayName;
  if (!user) return NextResponse.json({ detail: "Not signed in" }, { status: 401 });
  let res: Response;
  try {
    res = await fetch(`${(process.env.BACKEND_URL || "").replace(/\/$/, "")}${path}`, {
    method,
    headers: {
      Authorization: `Bearer ${process.env.BACKEND_FRONTEND_KEY}`,
      "X-Acting-User": user,
      "Content-Type": "application/json",
    },
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: "no-store",
    });
  } catch {
    return NextResponse.json({ detail: "Backend unreachable" }, { status: 502 });
  }
  return new NextResponse(await res.text(), {
    status: res.status,
    headers: { "content-type": "application/json" },
  });
}
