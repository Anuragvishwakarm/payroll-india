import { appLanguage } from "@/lib/language";
import { toApiError } from "@/lib/errors";

const BASE = "/api/proxy/";

// Callers pass backend paths without a trailing slash, e.g. "employees" or
// "payroll/runs/12/approve". Query strings are fine: "employees?search=a".
function url(path: string): string {
  return BASE + path.replace(/^\/+/, "").replace(/\/+(\?|$)/, "$1");
}

async function ensureOk(res: Response) {
  if (res.ok) return;
  if (res.status === 401 && typeof window !== "undefined") {
    window.location.assign("/login");
  }
  throw await toApiError(res);
}

type Init = Omit<RequestInit, "body"> & { json?: unknown; body?: BodyInit };

export async function api<T = unknown>(path: string, init: Init = {}): Promise<T> {
  const { json, headers, body: rawBody, ...rest } = init;
  const h = new Headers(headers);
  h.set("x-app-language", appLanguage());
  let body = rawBody;
  if (json !== undefined) {
    h.set("content-type", "application/json");
    body = JSON.stringify(json);
  }
  const res = await fetch(url(path), {
    ...rest,
    headers: h,
    body,
    credentials: "same-origin",
    cache: "no-store",
  });
  await ensureOk(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export function filenameFrom(disposition: string | null): string | null {
  if (!disposition) return null;
  const star = /filename\*\s*=\s*UTF-8''([^;]+)/i.exec(disposition);
  if (star) {
    try {
      return decodeURIComponent(star[1].trim());
    } catch {
      // fall through to the plain form
    }
  }
  const plain = /filename\s*=\s*"?([^";]+)"?/i.exec(disposition);
  return plain ? plain[1].trim() : null;
}

/** Downloads a file through the proxy (so the API audits it). No token in JS. */
export async function download(path: string, fallbackName = "download"): Promise<void> {
  const res = await fetch(url(path), { credentials: "same-origin", cache: "no-store", headers: { "x-app-language": appLanguage() } });
  await ensureOk(res); // a blocked bank file arrives here as an ApiError with the problem list
  const blob = await res.blob();
  const name = filenameFrom(res.headers.get("content-disposition")) ?? fallbackName;
  const href = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = href;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 10_000);
}
