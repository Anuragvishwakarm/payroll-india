// The language chosen in the app (the locale boundary keeps it in localStorage as "pr_locale").
// It is sent with every API call so the server's own messages come back in the same language.
export type AppLanguage = "en" | "hi" | "mr";

export function appLanguage(): AppLanguage {
  try {
    const raw = (window.localStorage.getItem("pr_locale") || "").replace(/"/g, "").trim().slice(0, 2).toLowerCase();
    if (raw === "hi" || raw === "mr") return raw;
  } catch {
    // no window (server) or storage blocked: English
  }
  return "en";
}