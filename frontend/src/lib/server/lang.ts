// Only these three values ever reach the backend as Accept-Language.
export function pickLang(value: string | null | undefined): "en" | "hi" | "mr" {
  const v = (value || "").trim().slice(0, 2).toLowerCase();
  return v === "hi" || v === "mr" ? v : "en";
}