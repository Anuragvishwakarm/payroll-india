"use client";

import { useTranslations } from "next-intl";
import { PayrollAdjustments } from "@/components/payroll-adjustments";
import { PayrollRuns } from "@/components/payroll-runs";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function PayrollPage() {
  const t = useTranslations("payroll");
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("title")}</h1>
      <Tabs defaultValue="runs">
        <TabsList>
          <TabsTrigger value="runs">{t("tabs.runs")}</TabsTrigger>
          <TabsTrigger value="adjustments">{t("tabs.adjustments")}</TabsTrigger>
        </TabsList>
        <TabsContent value="runs" className="mt-4">
          <PayrollRuns />
        </TabsContent>
        <TabsContent value="adjustments" className="mt-4">
          <PayrollAdjustments />
        </TabsContent>
      </Tabs>
    </div>
  );
}