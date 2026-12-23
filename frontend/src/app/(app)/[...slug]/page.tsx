"use client";

import { useTranslations } from "next-intl";

// Placeholder for screens that are built in later steps.
export default function ComingSoonPage() {
  const t = useTranslations("shell");
  return <p className="text-sm text-muted-foreground">{t("comingSoon")}</p>;
}