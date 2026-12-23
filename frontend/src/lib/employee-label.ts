// Employee fields are read defensively; only string values are used.
export function employeeLabel(rec: unknown): string {
  const r = (rec ?? {}) as Record<string, unknown>;
  const pick = (k: string) => (typeof r[k] === "string" ? (r[k] as string) : "");
  const full = pick("full_name") || pick("name") || [pick("first_name"), pick("last_name")].filter(Boolean).join(" ");
  const code = pick("employee_code") || pick("code");
  return [full, code && `(${code})`].filter(Boolean).join(" ") || String(r.id ?? "");
}

export function isExited(rec: unknown): boolean {
  return String((rec as Record<string, unknown> | null)?.status ?? "") === "exited";
}