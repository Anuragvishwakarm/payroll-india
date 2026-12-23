"use client";

import { useState } from "react";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { NativeSelect } from "@/components/native-select";
import { api, download } from "@/lib/api";
import { describeError } from "@/lib/errors";
import { monthLabel } from "@/lib/month";
import type { PayrollRun } from "@/lib/payroll-types";
import { currentTaxYear } from "@/lib/tax";
import { SettlementBankCard } from "@/components/settlement-bank-card";

const RUN_REPORTS: { key: string; ext: string }[] = [
  { key: "pf-ecr", ext: "txt" },
  { key: "esi-return", ext: "xlsx" },
  { key: "pt-challan", ext: "xlsx" },
  { key: "variance", ext: "xlsx" },
  { key: "lwf-statement", ext: "xlsx" },
];

export function ReportsPage() {
  const t = useTranslations("reports");
  const runs = useQuery({ queryKey: ["payroll/runs"], queryFn: () => api<PayrollRun[]>("payroll/runs") });
  const [run, setRun] = useState("");
  const [year, setYear] = useState(String(currentTaxYear()));
  const [quarter, setQuarter] = useState("1");
  const [busy, setBusy] = useState<string | null>(null);

  async function getFile(key: string, path: string, fallback: string) {
    setBusy(key);
    try {
      await download(path, fallback);
    } catch (e) {
      toast.error(describeError(e));
    } finally {
      setBusy(null);
    }
  }

  if (runs.isPending) return <Skeleton className="h-48 w-full" />;
  if (runs.isError) return <p className="text-sm text-destructive">{describeError(runs.error)}</p>;

  const ready = runs.data.filter((r) => r.status === "approved" || r.status === "locked");
  const selected = ready.find((r) => String(r.id) === run);
  const stamp = selected?.month.slice(0, 7) ?? "";

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>{t("monthly")}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-xs text-muted-foreground">{t("monthlyHint")}</p>
          <NativeSelect aria-label={t("run")} value={run} onChange={(e) => setRun(e.target.value)}>
            <option value="">{ready.length === 0 ? t("noRuns") : t("pickRun")}</option>
            {ready.map((r) => (
              <option key={r.id} value={String(r.id)}>
                {monthLabel(r.month)}
              </option>
            ))}
          </NativeSelect>
          <div className="flex flex-wrap gap-2">
            {RUN_REPORTS.map((r) => (
              <Button
                key={r.key}
                size="sm"
                variant="outline"
                disabled={!selected || busy !== null}
                onClick={() => getFile(r.key, `reports/runs/${run}/${r.key}`, `${r.key}-${stamp}.${r.ext}`)}
              >
                <Download className="size-4" />
                {t(`names.${r.key}`)}
              </Button>
            ))}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>{t("tds")}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-xs text-muted-foreground">{t("tdsHint")}</p>
          <div className="flex flex-wrap items-center gap-2">
            <Input type="number" aria-label={t("taxYear")} className="w-28" value={year} onChange={(e) => setYear(e.target.value)} />
            <NativeSelect aria-label={t("quarter")} value={quarter} onChange={(e) => setQuarter(e.target.value)}>
              {["1", "2", "3", "4"].map((q) => (
                <option key={q} value={q}>
                  {t("quarterN", { n: q })}
                </option>
              ))}
            </NativeSelect>
            <Button
              size="sm"
              variant="outline"
              disabled={!/^\d{4}$/.test(year) || busy !== null}
              onClick={() => getFile("tds", `reports/tds-return?tax_year=${year}&quarter=${quarter}`, `tds-return-${year}-Q${quarter}.xlsx`)}
            >
              <Download className="size-4" />
              {t("names.tds")}
            </Button>
          </div>
        </CardContent>
      </Card>
      <SettlementBankCard />
    </div>
  );
}
