export const LOCALES = ["en", "hi", "mr"] as const;
export type Locale = (typeof LOCALES)[number];
export const DEFAULT_LOCALE: Locale = "en";
export const LOCALE_KEY = "pr_locale";

// Names are shown in their own language so anyone can find theirs.
export const LOCALE_NAMES: Record<Locale, string> = {
  en: "English",
  hi: "\u0939\u093f\u0928\u094d\u0926\u0940",
  mr: "\u092e\u0930\u093e\u0920\u0940",
};

export function isLocale(value: string): value is Locale {
  return (LOCALES as readonly string[]).includes(value);
}