"use client";

import { createContext, useContext, useEffect, useSyncExternalStore, type ReactNode } from "react";
import { NextIntlClientProvider, type AbstractIntlMessages } from "next-intl";
import en from "../../messages/en.json";
import hi from "../../messages/hi.json";
import mr from "../../messages/mr.json";
import { DEFAULT_LOCALE, LOCALE_KEY, isLocale, type Locale } from "@/lib/locales";

const MESSAGES = { en, hi, mr } as unknown as Record<Locale, AbstractIntlMessages>;
const EVENT = "pr-locale-change";

// Kept in memory too, so the switch still works if the browser refuses storage.
let memory: Locale | null = null;

function read(): Locale {
  if (memory) return memory;
  try {
    const saved = window.localStorage.getItem(LOCALE_KEY);
    if (saved && isLocale(saved)) return saved;
  } catch {
    // storage unavailable: fall through to the default
  }
  return DEFAULT_LOCALE;
}

function subscribe(onChange: () => void) {
  window.addEventListener("storage", onChange);
  window.addEventListener(EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(EVENT, onChange);
  };
}

type Ctx = { locale: Locale; setLocale: (l: Locale) => void };
const LocaleContext = createContext<Ctx>({ locale: DEFAULT_LOCALE, setLocale: () => {} });
export const useLocaleSwitch = () => useContext(LocaleContext);

function setLocale(next: Locale) {
  memory = next;
  try {
    window.localStorage.setItem(LOCALE_KEY, next);
  } catch {
    // keep the in-memory choice
  }
  window.dispatchEvent(new Event(EVENT));
}

export function LocaleBoundary({ children }: { children: ReactNode }) {
  // the server and the first client render both use the default, so hydration always matches
  const locale = useSyncExternalStore(subscribe, read, () => DEFAULT_LOCALE);
  useEffect(() => {
    document.documentElement.lang = locale;
  }, [locale]);
  return (
    <LocaleContext.Provider value={{ locale, setLocale }}>
      <NextIntlClientProvider locale={locale} messages={MESSAGES[locale]} timeZone="Asia/Kolkata">
        {children}
      </NextIntlClientProvider>
    </LocaleContext.Provider>
  );
}