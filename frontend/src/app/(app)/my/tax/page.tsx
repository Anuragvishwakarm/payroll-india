"use client";

import { useTranslations } from "next-intl";
import { MyTax } from "@/components/my-tax";

export default function MyTaxPage() {
  const t = useTranslations("tax.my");
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("title")}</h1>
      <MyTax />
    </div>
  );
}