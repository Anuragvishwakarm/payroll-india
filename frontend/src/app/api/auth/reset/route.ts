import { pickLang } from "@/lib/server/lang";
import { NextRequest, NextResponse } from "next/server";
import { backendUrl } from "@/lib/server/backend";
import { sameOrigin } from "@/lib/server/origin";

const noStore = { "cache-control": "no-store" };

export async function POST(req: NextRequest) {
  if (!sameOrigin(req)) {
    return NextResponse.json({ detail: "bad_origin" }, { status: 403 });
  }
  let input: { uid?: unknown; token?: unknown; password?: unknown };
  try {
    input = await req.json();
  } catch {
    return NextResponse.json({ detail: "invalid_request" }, { status: 400, headers: noStore });
  }
  if (typeof input.uid !== "string" || typeof input.token !== "string" || typeof input.password !== "string") {
    return NextResponse.json({ detail: "invalid_request" }, { status: 400, headers: noStore });
  }

  let res: Response;
  try {
    res = await fetch(backendUrl("auth/password-reset/confirm"), {
      method: "POST",
      headers: { "content-type": "application/json", "accept-language": pickLang(req.headers.get("x-app-language")) },
      body: JSON.stringify({ uid: input.uid, token: input.token, password: input.password }),
      cache: "no-store",
    });
  } catch (e) {
    console.error("reset: backend unreachable", e);
    return NextResponse.json({ detail: "backend_unreachable" }, { status: 502, headers: noStore });
  }

  if (res.ok) {
    return NextResponse.json({ ok: true }, { headers: noStore });
  }
  if (res.status === 429) {
    return NextResponse.json({ detail: "too_many" }, { status: 429, headers: noStore });
  }
  if (res.status === 400) {
    const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
    if (data.code === "invalid_link" || "uid" in data || "token" in data) {
      return NextResponse.json({ code: "invalid_link" }, { status: 400, headers: noStore });
    }
    const password = Array.isArray(data.password)
      ? data.password.filter((m): m is string => typeof m === "string")
      : [];
    if (password.length > 0) {
      return NextResponse.json({ password }, { status: 400, headers: noStore });
    }
  }
  return NextResponse.json({ detail: "reset_failed" }, { status: 502, headers: noStore });
}
