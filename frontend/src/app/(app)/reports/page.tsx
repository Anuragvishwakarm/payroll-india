"use client";

import { useTranslations } from "next-intl";
import { ReportsPage } from "@/components/reports-page";

export default function ReportsRoute() {
  const t = useTranslations("reports");
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("title")}</h1>
      <ReportsPage />
    </div>
  );
}