/** Issues and warnings are stored as JSON; show strings as they are and objects as readable text. */
export function issueText(i: unknown): string {
  if (typeof i === "string") return i;
  if (i && typeof i === "object") {
    return Object.values(i as Record<string, unknown>)
      .map((v) => (typeof v === "string" || typeof v === "number" ? String(v) : JSON.stringify(v)))
      .join(" - ");
  }
  return String(i);
}