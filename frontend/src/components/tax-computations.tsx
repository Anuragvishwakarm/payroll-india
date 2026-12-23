"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import { useQuery } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { NativeSelect } from "@/components/native-select";
import { api } from "@/lib/api";
import { describeError } from "@/lib/errors";
import { money } from "@/lib/money";
import { monthLabel } from "@/lib/month";
import { currentTaxYear, type Computation } from "@/lib/tax";
import { useEmployeeNames } from "@/lib/use-employees";

export function TaxComputations() {
  const ta = useTranslations("tax");
  const t = useTranslations("tax.computations");
  const { employees, nameOf } = useEmployeeNames();
  const [year, setYear] = useState(String(currentTaxYear()));
  const [emp, setEmp] = useState("");
  const validYear = /^\d{4}$/.test(year);
  const list = useQuery({
    queryKey: ["tax/computations", year, emp],
    enabled: validYear,
    queryFn: () => api<Computation[]>(`tax/computations?tax_year=${year}${emp ? `&employee=${emp}` : ""}`),
  });

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
        <CardTitle>{t("title")}</CardTitle>
        <div className="flex items-center gap-2">
          <Input type="number" aria-label={ta("year")} className="w-24" value={year} onChange={(e) => setYear(e.target.value)} />
          <NativeSelect aria-label={ta("employee")} value={emp} onChange={(e) => setEmp(e.target.value)}>
            <option value="">{ta("allEmployees")}</option>
            {employees.map((e) => (
              <option key={e.id} value={String(e.id)}>
                {nameOf(e.id)}
              </option>
            ))}
          </NativeSelect>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        <p className="text-xs text-muted-foreground">{t("hint")}</p>
        {!validYear ? (
          <p className="text-sm text-muted-foreground">{ta("pickYear")}</p>
        ) : list.isPending ? (
          <Skeleton className="h-24 w-full" />
        ) : list.isError ? (
          <p className="text-sm text-destructive">{describeError(list.error)}</p>
        ) : list.data.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("none")}</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{t("month")}</TableHead>
                <TableHead>{ta("employee")}</TableHead>
                <TableHead>{t("regime")}</TableHead>
                <TableHead className="text-right">{t("taxableMonth")}</TableHead>
                <TableHead className="text-right">{t("taxableAnnual")}</TableHead>
                <TableHead className="text-right">{t("annualTax")}</TableHead>
                <TableHead className="text-right">{t("tds")}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {list.data.map((x) => (
                <TableRow key={x.id}>
                  <TableCell>{monthLabel(x.month)}</TableCell>
                  <TableCell className="font-medium">{nameOf(x.employee)}</TableCell>
                  <TableCell>{x.regime}</TableCell>
                  <TableCell className="text-right">{money(x.taxable_income_month)}</TableCell>
                  <TableCell className="text-right">{money(x.taxable_income_annual)}</TableCell>
                  <TableCell className="text-right">{money(x.annual_tax)}</TableCell>
                  <TableCell className="text-right font-medium">{money(x.tds_amount)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}