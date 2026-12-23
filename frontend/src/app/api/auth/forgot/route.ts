import { pickLang } from "@/lib/server/lang";
import { NextRequest, NextResponse } from "next/server";
import { backendUrl } from "@/lib/server/backend";
import { sameOrigin } from "@/lib/server/origin";

const noStore = { "cache-control": "no-store" };

export async function POST(req: NextRequest) {
  if (!sameOrigin(req)) {
    return NextResponse.json({ detail: "bad_origin" }, { status: 403 });
  }
  let input: { identifier?: unknown };
  try {
    input = await req.json();
  } catch {
    return NextResponse.json({ detail: "invalid_request" }, { status: 400, headers: noStore });
  }
  const identifier = typeof input.identifier === "string" ? input.identifier.trim().slice(0, 254) : "";
  if (!identifier) {
    return NextResponse.json({ detail: "invalid_request" }, { status: 400, headers: noStore });
  }

  let res: Response;
  try {
    res = await fetch(backendUrl("auth/password-reset/request"), {
      method: "POST",
      headers: { "content-type": "application/json", "accept-language": pickLang(req.headers.get("x-app-language")) },
      body: JSON.stringify({ identifier }),
      cache: "no-store",
    });
  } catch (e) {
    console.error("forgot: backend unreachable", e);
    return NextResponse.json({ detail: "backend_unreachable" }, { status: 502, headers: noStore });
  }

  if (res.status === 429) {
    return NextResponse.json({ detail: "too_many" }, { status: 429, headers: noStore });
  }
  if (!res.ok) {
    return NextResponse.json({ detail: "request_failed" }, { status: 502, headers: noStore });
  }
  // The same answer whether or not an account matched.
  return NextResponse.json({ ok: true }, { headers: noStore });
}
