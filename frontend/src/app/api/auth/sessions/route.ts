import { NextRequest, NextResponse } from "next/server";
import { sameOrigin } from "@/lib/server/origin";
import { pickLang } from "@/lib/server/lang";
import { sessionCall } from "@/lib/server/session-call";

export async function POST(req: NextRequest) {
  if (!sameOrigin(req)) {
    return NextResponse.json({ detail: "bad_origin" }, { status: 403 });
  }
  return sessionCall("auth/sessions/end-others", {}, pickLang(req.headers.get("x-app-language")));
}