"use client";

import { useTranslations } from "next-intl";
import { NativeSelect } from "@/components/native-select";
import { useLocaleSwitch } from "@/components/locale-boundary";
import { LOCALES, LOCALE_NAMES, isLocale } from "@/lib/locales";

export function LanguageSwitcher() {
  const t = useTranslations("shell");
  const { locale, setLocale } = useLocaleSwitch();
  return (
    <NativeSelect
      aria-label={t("language")}
      value={locale}
      onChange={(e) => {
        if (isLocale(e.target.value)) setLocale(e.target.value);
      }}
    >
      {LOCALES.map((l) => (
        <option key={l} value={l}>
          {LOCALE_NAMES[l]}
        </option>
      ))}
    </NativeSelect>
  );
}