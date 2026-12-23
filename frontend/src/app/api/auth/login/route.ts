import { NextRequest, NextResponse } from "next/server";
import { backendUrl, setSession } from "@/lib/server/backend";
import { sameOrigin } from "@/lib/server/origin";

const noStore = { "cache-control": "no-store" };

export async function POST(req: NextRequest) {
  if (!sameOrigin(req)) {
    return NextResponse.json({ detail: "bad_origin" }, { status: 403 });
  }
  let creds: { username?: string; password?: string };
  try {
    creds = await req.json();
  } catch {
    return NextResponse.json({ detail: "invalid_credentials" }, { status: 400 });
  }

  let res: Response;
  try {
    res = await fetch(backendUrl("auth/login"), {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ username: creds.username, password: creds.password }),
      cache: "no-store",
    });
  } catch (e) {
    console.error("login: backend unreachable", e);
    return NextResponse.json({ detail: "backend_unreachable" }, { status: 502 });
  }

  if (res.status === 400 || res.status === 401) {
    return NextResponse.json({ detail: "invalid_credentials" }, { status: 401, headers: noStore });
  }
  if (!res.ok) {
    return NextResponse.json({ detail: "login_failed" }, { status: 502, headers: noStore });
  }

  const data = (await res.json()) as { access: string; refresh: string; user: unknown };
  await setSession(data.access, data.refresh);
  // Tokens stay in httpOnly cookies; the browser only gets the user object.
  return NextResponse.json({ user: data.user }, { headers: noStore });
}