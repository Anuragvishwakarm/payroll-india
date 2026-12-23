"use client";

import { useState } from "react";
import Link from "next/link";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Calculator, Check, Download, Eye, Lock, RotateCcw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { RunStatusBadge } from "@/components/run-status-badge";
import { api, download } from "@/lib/api";
import { describeError } from "@/lib/errors";
import { issueText } from "@/lib/issue-text";
import { money } from "@/lib/money";
import { dateTime, monthLabel } from "@/lib/month";
import { canApprove, canPrepare } from "@/lib/payroll-roles";
import type { PayrollRun, Payslip } from "@/lib/payroll-types";
import { useMe } from "@/lib/use-me";

type Confirm = "approve" | "lock" | "reopen";
const GROUPS: [string, string][] = [
  ["earning", "earnings"],
  ["deduction", "deductions"],
  ["employer", "employer"],
];

export function RunDetail({ id }: { id: string }) {
  const t = useTranslations("payroll");
  const c = useTranslations("common");
  const qc = useQueryClient();
  const { data: me } = useMe();
  const prepare = me ? canPrepare(me.role) : false;
  const approve = me ? canApprove(me.role) : false;

  const run = useQuery({ queryKey: ["payroll/run", id], queryFn: () => api<PayrollRun>(`payroll/runs/${id}`) });
  const slips = useQuery({
    queryKey: ["payroll/payslips", id],
    queryFn: () => api<Payslip[]>(`payroll/payslips?run=${id}`),
  });

  const [confirm, setConfirm] = useState<Confirm | null>(null);
  const [viewing, setViewing] = useState<Payslip | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const act = useMutation({
    mutationFn: (action: string) => api<PayrollRun>(`payroll/runs/${id}/${action}`, { method: "POST", json: {} }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["payroll/run", id] });
      qc.invalidateQueries({ queryKey: ["payroll/payslips", id] });
      qc.invalidateQueries({ queryKey: ["payroll/runs"] });
    },
  });

  async function runAction(action: string) {
    try {
      await act.mutateAsync(action);
      toast.success(t(`done.${action}`));
    } catch (e) {
      toast.error(describeError(e));
    } finally {
      setConfirm(null);
    }
  }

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

  if (run.isPending) return <Skeleton className="h-64 w-full" />;
  if (run.isError) return <p className="text-sm text-destructive">{describeError(run.error)}</p>;

  const r = run.data;
  const label = monthLabel(r.month);
  const stamp = r.month.slice(0, 7);
  const issues = Array.isArray(r.issues) ? r.issues : [];
  const filesOpen = r.status === "approved" || r.status === "locked";

  return (
    <div className="space-y-4">
      <div>
        <Link href="/payroll" className="text-sm text-muted-foreground hover:underline">
          {t("back")}
        </Link>
        <div className="mt-1 flex flex-wrap items-center gap-2">
          <h1 className="text-xl font-semibold">{t("runTitle", { month: label })}</h1>
          <RunStatusBadge status={r.status} />
        </div>
        <p className="text-xs text-muted-foreground">
          {t("calculatedAt")}: {dateTime(r.calculated_at)} | {t("approvedAt")}: {dateTime(r.approved_at)} |{" "}
          {t("lockedAt")}: {dateTime(r.locked_at)}
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        {prepare && (r.status === "draft" || r.status === "calculated") && (
          <Button size="sm" onClick={() => runAction("calculate")} disabled={act.isPending}>
            <Calculator className="size-4" />
            {r.status === "draft" ? t("calculate") : t("recalculate")}
          </Button>
        )}
        {approve && r.status === "calculated" && (
          <Button size="sm" onClick={() => setConfirm("approve")} disabled={act.isPending}>
            <Check className="size-4" />
            {t("approve")}
          </Button>
        )}
        {approve && r.status === "approved" && (
          <Button size="sm" onClick={() => setConfirm("lock")} disabled={act.isPending}>
            <Lock className="size-4" />
            {t("lock")}
          </Button>
        )}
        {prepare && r.status === "approved" && (
          <Button size="sm" variant="outline" onClick={() => setConfirm("reopen")} disabled={act.isPending}>
            <RotateCcw className="size-4" />
            {t("reopen")}
          </Button>
        )}
        {filesOpen && (
          <>
            <Button
              size="sm"
              variant="outline"
              disabled={busy !== null}
              onClick={() => getFile("zip", `payroll/runs/${id}/payslips-zip`, `payslips-${stamp}.zip`)}
            >
              <Download className="size-4" />
              {t("zip")}
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={busy !== null}
              onClick={() => getFile("register", `payroll/runs/${id}/salary-register`, `salary-register-${stamp}.xlsx`)}
            >
              <Download className="size-4" />
              {t("register")}
            </Button>
            {approve && (
              <Button
                size="sm"
                variant="outline"
                disabled={busy !== null}
                onClick={() => getFile("bank", `payroll/runs/${id}/bank-file`, `bank-file-${stamp}.csv`)}
              >
                <Download className="size-4" />
                {t("bankFile")}
              </Button>
            )}
          </>
        )}
      </div>
      {!filesOpen && <p className="text-xs text-muted-foreground">{t("filesHint")}</p>}

      {issues.length > 0 && (
        <Card className="border-destructive">
          <CardHeader>
            <CardTitle className="text-destructive">{t("issues", { count: issues.length })}</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="list-disc space-y-1 pl-5 text-sm">
              {issues.map((i, n) => (
                <li key={n}>{issueText(i)}</li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardContent className="grid gap-3 pt-6 sm:grid-cols-5">
          {[
            [t("payslips"), String(r.totals?.payslips ?? 0)],
            [t("gross"), money(r.totals?.gross)],
            [t("deductions"), money(r.totals?.deductions)],
            [t("net"), money(r.totals?.net)],
            [t("employerContributions"), money(r.totals?.employer_contributions)],
          ].map(([name, value]) => (
            <div key={name}>
              <p className="text-xs text-muted-foreground">{name}</p>
              <p className="text-lg font-semibold">{value}</p>
            </div>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>{t("payslips")}</CardTitle>
        </CardHeader>
        <CardContent>
          {slips.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : slips.isError ? (
            <p className="text-sm text-destructive">{describeError(slips.error)}</p>
          ) : slips.data.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("noPayslips")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("employee")}</TableHead>
                  <TableHead className="text-right">{t("paidDays")}</TableHead>
                  <TableHead className="text-right">{t("lop")}</TableHead>
                  <TableHead className="text-right">{t("gross")}</TableHead>
                  <TableHead className="text-right">{t("deductions")}</TableHead>
                  <TableHead className="text-right">{t("net")}</TableHead>
                  <TableHead>{t("warnings")}</TableHead>
                  <TableHead className="w-32 text-right">{c("actions")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {slips.data.map((p) => (
                  <TableRow key={p.id}>
                    <TableCell className="font-medium">
                      {p.employee_name} <span className="text-muted-foreground">({p.employee_code})</span>
                    </TableCell>
                    <TableCell className="text-right">{p.paid_days}</TableCell>
                    <TableCell className="text-right">{p.lop_days}</TableCell>
                    <TableCell className="text-right">{money(p.gross_earnings)}</TableCell>
                    <TableCell className="text-right">{money(p.total_deductions)}</TableCell>
                    <TableCell className="text-right">{money(p.net_pay)}</TableCell>
                    <TableCell>
                      {p.warnings.length > 0 ? <Badge variant="destructive">{p.warnings.length}</Badge> : "-"}
                    </TableCell>
                    <TableCell className="text-right">
                      <Button variant="ghost" size="sm" aria-label={t("view")} onClick={() => setViewing(p)}>
                        <Eye className="size-4" />
                      </Button>
                      {filesOpen && (
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={t("pdf")}
                          disabled={busy !== null}
                          onClick={() => getFile(`pdf${p.id}`, `payroll/payslips/${p.id}/pdf`, `payslip-${p.employee_code}-${stamp}.pdf`)}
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

      <Dialog open={viewing !== null} onOpenChange={(open) => !open && setViewing(null)}>
        <DialogContent className="max-w-xl">
          <DialogHeader>
            <DialogTitle>
              {viewing?.employee_name} ({viewing?.employee_code}) - {label}
            </DialogTitle>
          </DialogHeader>
          {viewing && (
            <div className="space-y-4">
              <p className="text-sm text-muted-foreground">
                {t("daysLine", { paid: viewing.paid_days, total: viewing.month_days, lop: viewing.lop_days })}
              </p>
              {GROUPS.map(([kind, key]) => {
                const lines = viewing.lines.filter((l) => l.kind === kind);
                if (lines.length === 0) return null;
                return (
                  <div key={kind}>
                    <p className="mb-1 text-sm font-medium">{t(`group.${key}`)}</p>
                    <Table>
                      <TableBody>
                        {lines.map((l) => (
                          <TableRow key={`${l.code}-${l.name}`}>
                            <TableCell>
                              {l.name}
                              {l.note && <span className="block text-xs text-muted-foreground">{l.note}</span>}
                            </TableCell>
                            <TableCell className="text-right">{money(l.amount)}</TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                );
              })}
              <dl className="grid grid-cols-2 gap-1 text-sm">
                <dt>{t("gross")}</dt>
                <dd className="text-right">{money(viewing.gross_earnings)}</dd>
                <dt>{t("deductions")}</dt>
                <dd className="text-right">{money(viewing.total_deductions)}</dd>
                <dt className="font-semibold">{t("net")}</dt>
                <dd className="text-right font-semibold">{money(viewing.net_pay)}</dd>
                <dt className="text-muted-foreground">{t("employerContributions")}</dt>
                <dd className="text-right text-muted-foreground">{money(viewing.employer_contributions)}</dd>
              </dl>
              {viewing.warnings.length > 0 && (
                <ul className="list-disc space-y-1 pl-5 text-sm text-destructive">
                  {viewing.warnings.map((w, n) => (
                    <li key={n}>{issueText(w)}</li>
                  ))}
                </ul>
              )}
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setViewing(null)}>
              {c("cancel")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={confirm !== null} onOpenChange={(open) => !open && setConfirm(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{confirm ? t(`confirm.${confirm}.title`) : ""}</DialogTitle>
          </DialogHeader>
          <p className="text-sm">{confirm ? t(`confirm.${confirm}.text`, { month: label }) : ""}</p>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirm(null)}>
              {c("cancel")}
            </Button>
            <Button onClick={() => confirm && runAction(confirm)} disabled={act.isPending}>
              {confirm ? t(confirm) : ""}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}