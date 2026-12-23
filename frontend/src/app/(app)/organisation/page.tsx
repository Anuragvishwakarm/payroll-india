"use client";

import { useTranslations } from "next-intl";
import { BranchesCrud } from "@/components/branches-crud";
import { CompanyTab } from "@/components/company-tab";
import { HolidaysCrud } from "@/components/holidays";
import { NameCrud } from "@/components/name-crud";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function OrganisationPage() {
  const t = useTranslations("org");

  const labels = (key: "departments" | "designations") => ({
    title: t(`${key}.title`),
    name: t(`${key}.name`),
    addTitle: t(`${key}.addTitle`),
    editTitle: t(`${key}.editTitle`),
    deleteTitle: t(`${key}.deleteTitle`),
  });

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("title")}</h1>
      <Tabs defaultValue="company">
        <TabsList>
          <TabsTrigger value="company">{t("company.title")}</TabsTrigger>
          <TabsTrigger value="branches">{t("branches.title")}</TabsTrigger>
          <TabsTrigger value="departments">{t("departments.title")}</TabsTrigger>
          <TabsTrigger value="designations">{t("designations.title")}</TabsTrigger>
          <TabsTrigger value="holidays">{t("holidays.title")}</TabsTrigger>
        </TabsList>
        <TabsContent value="company" className="mt-4">
          <CompanyTab />
        </TabsContent>
        <TabsContent value="branches" className="mt-4">
          <BranchesCrud />
        </TabsContent>
        <TabsContent value="departments" className="mt-4">
          <NameCrud path="departments" labels={labels("departments")} />
        </TabsContent>
        <TabsContent value="holidays" className="mt-4">
          <HolidaysCrud />
        </TabsContent>
        <TabsContent value="designations" className="mt-4">
          <NameCrud path="designations" labels={labels("designations")} />
        </TabsContent>
      </Tabs>
    </div>
  );
}