import { pickLang } from "@/lib/server/lang";
import { cookies } from "next/headers";
import { NextRequest, NextResponse } from "next/server";
import { ACCESS_COOKIE } from "@/lib/cookie-names";
import { backendUrl, clearSession, refreshAccess } from "@/lib/server/backend";
import { sameOrigin } from "@/lib/server/origin";

// First path segment must be one of these. auth/login and auth/refresh are
// deliberately not reachable here; only auth/me is.
const ALLOWED = new Set([
  "company", "branches", "employees", "departments", "designations",
  "salary", "attendance", "payroll", "tax", "audit", "reports",
  "settlements", "me", "users",
]);

function isAllowed(segments: string[]): boolean {
  if (segments.length === 0) return false;
  if (segments.some((s) => s === "" || s === "." || s === ".." || s.includes("/") || s.includes("\\"))) {
    return false;
  }
  if (segments[0] === "auth") return segments.length === 2 && segments[1] === "me";
  return ALLOWED.has(segments[0]);
}

function call(url: string, req: NextRequest, body: ArrayBuffer | undefined, access: string) {
  const headers = new Headers();
  headers.set("authorization", `Bearer ${access}`);
  headers.set("accept", req.headers.get("accept") ?? "application/json");
  headers.set("accept-language", pickLang(req.headers.get("x-app-language")));
  const ct = req.headers.get("content-type");
  if (ct) headers.set("content-type", ct); // keeps multipart boundary for uploads
  return fetch(url, { method: req.method, headers, body, cache: "no-store" });
}

function toResponse(res: Response): NextResponse {
  const headers = new Headers();
  for (const name of ["content-type", "content-disposition"]) {
    const v = res.headers.get(name);
    if (v) headers.set(name, v);
  }
  headers.set("cache-control", "no-store");
  return new NextResponse(res.body, { status: res.status, headers });
}

async function expired() {
  await clearSession();
  return NextResponse.json({ detail: "session_expired" }, { status: 401 });
}

async function handle(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  if (!isAllowed(path)) return NextResponse.json({ detail: "Not found" }, { status: 404 });
  if (!sameOrigin(req)) return NextResponse.json({ detail: "bad_origin" }, { status: 403 });

  const hasBody = req.method !== "GET" && req.method !== "HEAD";
  const raw = hasBody ? await req.arrayBuffer() : undefined;
  const body = raw && raw.byteLength > 0 ? raw : undefined;
  const url = backendUrl(path.map(encodeURIComponent).join("/"), req.nextUrl.search);

  const jar = await cookies();
  const access = jar.get(ACCESS_COOKIE)?.value ?? (await refreshAccess());
  if (!access) return expired();

  try {
    let res = await call(url, req, body, access);
    if (res.status === 401) {
      const fresh = await refreshAccess();
      if (!fresh) return expired();
      res = await call(url, req, body, fresh);
    }
    return toResponse(res);
  } catch (e) {
    console.error("proxy: backend unreachable", e);
    return NextResponse.json({ detail: "backend_unreachable" }, { status: 502 });
  }
}

export const GET = handle;
export const POST = handle;
export const PUT = handle;
export const PATCH = handle;
export const DELETE = handle;
export const OPTIONS = handle;
