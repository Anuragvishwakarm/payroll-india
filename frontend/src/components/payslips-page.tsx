"use client";

import { useState } from "react";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useQuery } from "@tanstack/react-query";
import { Download, Eye } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { NativeSelect } from "@/components/native-select";
import { PayslipDialog } from "@/components/payslip-dialog";
import { api, download } from "@/lib/api";
import { describeError } from "@/lib/errors";
import { money } from "@/lib/money";
import { monthLabel } from "@/lib/month";
import type { PayrollRun, Payslip } from "@/lib/payroll-types";
import { useMe } from "@/lib/use-me";

export function PayslipsPage() {
  const t = useTranslations("payslips");
  const p = useTranslations("payroll");
  const c = useTranslations("common");
  const { data: me } = useMe();
  const staff = !!me && me.role !== "employee";

  const [run, setRun] = useState("");
  const [q, setQ] = useState("");
  const [viewing, setViewing] = useState<Payslip | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const runs = useQuery({ queryKey: ["payroll/runs"], enabled: staff, queryFn: () => api<PayrollRun[]>("payroll/runs") });
  const slips = useQuery({
    queryKey: ["payroll/payslips-all", run],
    enabled: !!me,
    queryFn: () => api<Payslip[]>(run ? `payroll/payslips?run=${run}` : "payroll/payslips"),
  });

  if (!me) return <Skeleton className="h-64 w-full" />;

  const status = new Map((runs.data ?? []).map((r) => [String(r.id), r.status]));
  const pdfReady = (s: Payslip) => !staff || ["approved", "locked"].includes(status.get(String(s.run)) ?? "");
  const needle = q.trim().toLowerCase();
  const rows = [...(slips.data ?? [])]
    .filter((s) => !needle || s.employee_name.toLowerCase().includes(needle) || s.employee_code.toLowerCase().includes(needle))
    .sort((a, b) => b.month.localeCompare(a.month) || a.employee_code.localeCompare(b.employee_code));

  async function getPdf(s: Payslip) {
    setBusy(String(s.id));
    try {
      await download(`payroll/payslips/${s.id}/pdf`, `payslip-${s.employee_code}-${s.month.slice(0, 7)}.pdf`);
    } catch (e) {
      toast.error(describeError(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{staff ? t("title") : t("myTitle")}</h1>
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle>{t("list")}</CardTitle>
          {staff && (
            <div className="flex flex-wrap items-center gap-2">
              <NativeSelect aria-label={t("month")} value={run} onChange={(e) => setRun(e.target.value)}>
                <option value="">{t("allMonths")}</option>
                {(runs.data ?? []).map((r) => (
                  <option key={r.id} value={String(r.id)}>
                    {monthLabel(r.month)}
                  </option>
                ))}
              </NativeSelect>
              <Input
                className="w-56"
                placeholder={t("search")}
                aria-label={t("search")}
                value={q}
                onChange={(e) => setQ(e.target.value)}
              />
            </div>
          )}
        </CardHeader>
        <CardContent>
          {slips.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : slips.isError ? (
            <p className="text-sm text-destructive">{describeError(slips.error)}</p>
          ) : rows.length === 0 ? (
            <p className="text-sm text-muted-foreground">{staff ? t("noRows") : t("noRowsMine")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("month")}</TableHead>
                  {staff && <TableHead>{p("employee")}</TableHead>}
                  <TableHead className="text-right">{p("paidDays")}</TableHead>
                  <TableHead className="text-right">{p("gross")}</TableHead>
                  <TableHead className="text-right">{p("deductions")}</TableHead>
                  <TableHead className="text-right">{p("net")}</TableHead>
                  <TableHead className="w-24 text-right">{c("actions")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((s) => (
                  <TableRow key={s.id}>
                    <TableCell>{monthLabel(s.month)}</TableCell>
                    {staff && (
                      <TableCell className="font-medium">
                        {s.employee_name} <span className="text-muted-foreground">({s.employee_code})</span>
                      </TableCell>
                    )}
                    <TableCell className="text-right">{s.paid_days}</TableCell>
                    <TableCell className="text-right">{money(s.gross_earnings)}</TableCell>
                    <TableCell className="text-right">{money(s.total_deductions)}</TableCell>
                    <TableCell className="text-right font-medium">{money(s.net_pay)}</TableCell>
                    <TableCell className="text-right">
                      <Button variant="ghost" size="sm" aria-label={t("view")} onClick={() => setViewing(s)}>
                        <Eye className="size-4" />
                      </Button>
                      {pdfReady(s) && (
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={t("pdf")}
                          disabled={busy !== null}
                          onClick={() => getPdf(s)}
                        >
                          <Download className="size-4" />
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
      <PayslipDialog slip={viewing} onClose={() => setViewing(null)} />
    </div>
  );
}