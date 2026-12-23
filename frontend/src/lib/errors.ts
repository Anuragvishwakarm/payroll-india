export type ParsedError = { messages: string[]; fields: Record<string, string> };

export class ApiError extends Error {
  status: number;
  messages: string[];
  fields: Record<string, string>;

  constructor(status: number, parsed: ParsedError) {
    super(parsed.messages[0] ?? `Request failed (${status})`);
    this.status = status;
    this.messages = parsed.messages;
    this.fields = parsed.fields;
  }
}

function flatten(v: unknown): string[] {
  if (typeof v === "string") return [v];
  if (Array.isArray(v)) return v.flatMap(flatten);
  if (v && typeof v === "object") return Object.values(v).flatMap(flatten);
  return [];
}

function defaultMessage(status: number): string {
  if (status === 401) return "Your session has expired. Please sign in again.";
  if (status === 403) return "You do not have permission to do this.";
  if (status === 404) return "Not found.";
  if (status >= 500) return "Server error. Please try again.";
  return "The request could not be completed.";
}

/**
 * Django returns: ["msg", ...]  |  {"field": ["msg"]}  |  {"detail": "msg"}
 * Maps to general messages plus per-field messages (for form fields).
 */
export function parseErrorBody(status: number, body: unknown): ParsedError {
  if (status === 401) return { messages: [defaultMessage(401)], fields: {} };

  const messages: string[] = [];
  const fields: Record<string, string> = {};

  if (typeof body === "string" || Array.isArray(body)) {
    messages.push(...flatten(body));
  } else if (body && typeof body === "object") {
    for (const [key, value] of Object.entries(body as Record<string, unknown>)) {
      const list = flatten(value);
      if (list.length === 0) continue;
      if (key === "detail" || key === "non_field_errors") messages.push(...list);
      else fields[key] = list.join(" ");
    }
  }

  if (status === 404 || status >= 500) {
    // Do not show raw server text for these; show the plain message.
    return { messages: [defaultMessage(status)], fields: {} };
  }
  if (messages.length === 0 && Object.keys(fields).length === 0) {
    messages.push(defaultMessage(status));
  }
  return { messages, fields };
}

export async function toApiError(res: Response): Promise<ApiError> {
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    // not JSON (for example an HTML error page)
  }
  return new ApiError(res.status, parseErrorBody(res.status, body));
}

/** One string for a toast. */
export function describeError(e: unknown): string {
  if (e instanceof ApiError) {
    const fieldText = Object.entries(e.fields).map(([k, v]) => `${k}: ${v}`);
    return [...e.messages, ...fieldText].join(" ");
  }
  return e instanceof Error ? e.message : "Something went wrong.";
}