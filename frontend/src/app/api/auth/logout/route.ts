import { NextRequest, NextResponse } from "next/server";
import { clearSession } from "@/lib/server/backend";
import { sameOrigin } from "@/lib/server/origin";

export async function POST(req: NextRequest) {
  if (!sameOrigin(req)) {
    return NextResponse.json({ detail: "bad_origin" }, { status: 403 });
  }
  await clearSession();
  return NextResponse.json({ ok: true }, { headers: { "cache-control": "no-store" } });
}