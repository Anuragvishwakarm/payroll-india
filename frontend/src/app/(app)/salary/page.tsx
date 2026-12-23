"use client";

import { useTranslations } from "next-intl";
import { SalaryComponents } from "@/components/salary-components";
import { SalaryStructures } from "@/components/salary-structures";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function SalaryPage() {
  const t = useTranslations("salary");
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("title")}</h1>
      <Tabs defaultValue="components">
        <TabsList>
          <TabsTrigger value="components">{t("components.title")}</TabsTrigger>
          <TabsTrigger value="structures">{t("structures.title")}</TabsTrigger>
        </TabsList>
        <TabsContent value="components" className="mt-4">
          <SalaryComponents />
        </TabsContent>
        <TabsContent value="structures" className="mt-4">
          <SalaryStructures />
        </TabsContent>
      </Tabs>
    </div>
  );
}