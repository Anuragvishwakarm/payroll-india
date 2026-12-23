import type { NextRequest } from "next/server";

const SAFE = new Set(["GET", "HEAD", "OPTIONS"]);

/** CSRF guard: state-changing requests must come from our own origin. */
export function sameOrigin(req: NextRequest): boolean {
  if (SAFE.has(req.method)) return true;
  const origin = req.headers.get("origin");
  const host = req.headers.get("host");
  if (!origin || !host) return false;
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}