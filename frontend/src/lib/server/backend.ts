import { cookies } from "next/headers";
import { ACCESS_COOKIE, REFRESH_COOKIE } from "@/lib/cookie-names";

// Match SIMPLE_JWT in backend settings: access 30 min, refresh 1 day.
const ACCESS_MAX_AGE = 29 * 60;
const REFRESH_MAX_AGE = 24 * 60 * 60;

const cookieBase = {
  httpOnly: true,
  sameSite: "lax" as const,
  secure: process.env.NODE_ENV === "production",
  path: "/",
};

export function backendUrl(path: string, search = ""): string {
  const base = (process.env.BACKEND_URL ?? "").replace(/\/+$/, "");
  if (!base) throw new Error("BACKEND_URL is not set in .env.local");
  const clean = path.replace(/^\/+/, "").replace(/\/+$/, "");
  // Django routes all end with a slash.
  return `${base}/${clean}/${search}`;
}

export async function setSession(access: string, refresh?: string) {
  const jar = await cookies();
  jar.set(ACCESS_COOKIE, access, { ...cookieBase, maxAge: ACCESS_MAX_AGE });
  if (refresh) {
    jar.set(REFRESH_COOKIE, refresh, { ...cookieBase, maxAge: REFRESH_MAX_AGE });
  }
}

export async function clearSession() {
  const jar = await cookies();
  jar.delete(ACCESS_COOKIE);
  jar.delete(REFRESH_COOKIE);
}

/** Uses the refresh cookie to get a new access token. Returns it, or null. */
export async function refreshAccess(): Promise<string | null> {
  const jar = await cookies();
  const refresh = jar.get(REFRESH_COOKIE)?.value;
  if (!refresh) return null;
  try {
    const res = await fetch(backendUrl("auth/refresh"), {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ refresh }),
      cache: "no-store",
    });
    if (!res.ok) return null;
    const data = (await res.json()) as { access?: string; refresh?: string };
    if (!data.access) return null;
    await setSession(data.access, data.refresh);
    return data.access;
  } catch (e) {
    console.error("refresh failed", e);
    return null;
  }
}