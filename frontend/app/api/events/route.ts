import { NextRequest } from "next/server";
import { proxy } from "@/lib/backend";

export const dynamic = "force-dynamic";

export async function GET(req: NextRequest) {
  return proxy("GET", `/events${req.nextUrl.search}`);
}
export async function POST(req: NextRequest) {
  return proxy("POST", "/events", await req.json());
}
