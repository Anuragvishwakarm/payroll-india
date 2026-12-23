"use client";

import { useTranslations } from "next-intl";
import { TaxAdjustments } from "@/components/tax-adjustments";
import { TaxComputations } from "@/components/tax-computations";
import { TaxDeclarations } from "@/components/tax-declarations";
import { TaxOpenings } from "@/components/tax-openings";
import { TaxRegimes } from "@/components/tax-regimes";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function TaxPage() {
  const t = useTranslations("tax");
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("title")}</h1>
      <Tabs defaultValue="declarations">
        <TabsList>
          <TabsTrigger value="declarations">{t("tabs.declarations")}</TabsTrigger>
          <TabsTrigger value="openings">{t("tabs.openings")}</TabsTrigger>
          <TabsTrigger value="adjustments">{t("tabs.adjustments")}</TabsTrigger>
          <TabsTrigger value="regimes">{t("tabs.regimes")}</TabsTrigger>
          <TabsTrigger value="computations">{t("tabs.computations")}</TabsTrigger>
        </TabsList>
        <TabsContent value="declarations" className="mt-4"><TaxDeclarations /></TabsContent>
        <TabsContent value="openings" className="mt-4"><TaxOpenings /></TabsContent>
        <TabsContent value="adjustments" className="mt-4"><TaxAdjustments /></TabsContent>
        <TabsContent value="regimes" className="mt-4"><TaxRegimes /></TabsContent>
        <TabsContent value="computations" className="mt-4"><TaxComputations /></TabsContent>
      </Tabs>
    </div>
  );
}