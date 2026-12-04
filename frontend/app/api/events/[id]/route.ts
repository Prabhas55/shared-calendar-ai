import { NextRequest } from "next/server";
import { proxy } from "@/lib/backend";

export const dynamic = "force-dynamic";

export async function PATCH(req: NextRequest, { params }: { params: { id: string } }) {
  return proxy("PATCH", `/events/${encodeURIComponent(params.id)}`, await req.json());
}
export async function DELETE(_: NextRequest, { params }: { params: { id: string } }) {
  return proxy("DELETE", `/events/${encodeURIComponent(params.id)}`);
}
