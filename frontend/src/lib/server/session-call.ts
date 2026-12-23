import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { ACCESS_COOKIE } from "@/lib/cookie-names";
import { backendUrl, refreshAccess, setSession } from "@/lib/server/backend";

const noStore = { "cache-control": "no-store" };

/**
 * Calls a backend endpoint that signs the user out of other devices and answers with new tokens for this
 * browser. The tokens go into httpOnly cookies; the browser only gets { ok: true } or the backend's error.
 */
export async function sessionCall(path: string, body: unknown, lang: string): Promise<NextResponse> {
  const jar = await cookies();
  const access = jar.get(ACCESS_COOKIE)?.value ?? (await refreshAccess());
  if (!access) return NextResponse.json({ detail: "expired" }, { status: 401, headers: noStore });

  let res: Response;
  try {
    res = await fetch(backendUrl(path), {
      method: "POST",
      headers: { "content-type": "application/json", authorization: `Bearer ${access}`, "accept-language": lang },
      body: JSON.stringify(body),
      cache: "no-store",
    });
  } catch (e) {
    console.error("session call: backend unreachable", e);
    return NextResponse.json({ detail: "backend_unreachable" }, { status: 502, headers: noStore });
  }

  if (res.ok) {
    const data = (await res.json().catch(() => ({}))) as { access?: string; refresh?: string };
    if (!data.access || !data.refresh) {
      return NextResponse.json({ detail: "request_failed" }, { status: 502, headers: noStore });
    }
    await setSession(data.access, data.refresh);
    return NextResponse.json({ ok: true }, { headers: noStore });
  }
  if (res.status === 400 || res.status === 401 || res.status === 429) {
    const data = await res.json().catch(() => ({}));
    return NextResponse.json(data, { status: res.status, headers: noStore });
  }
  return NextResponse.json({ detail: "request_failed" }, { status: 502, headers: noStore });
}