import { NextRequest, NextResponse } from "next/server";
import { sameOrigin } from "@/lib/server/origin";
import { pickLang } from "@/lib/server/lang";
import { sessionCall } from "@/lib/server/session-call";

export async function POST(req: NextRequest) {
  if (!sameOrigin(req)) {
    return NextResponse.json({ detail: "bad_origin" }, { status: 403 });
  }
  let input: { current_password?: unknown; new_password?: unknown };
  try {
    input = await req.json();
  } catch {
    return NextResponse.json({ detail: "invalid_request" }, { status: 400 });
  }
  if (typeof input.current_password !== "string" || typeof input.new_password !== "string") {
    return NextResponse.json({ detail: "invalid_request" }, { status: 400 });
  }
  return sessionCall(
    "auth/change-password",
    { current_password: input.current_password, new_password: input.new_password },
    pickLang(req.headers.get("x-app-language")),
  );
}