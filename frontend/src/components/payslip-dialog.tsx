"use client";

import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TableBody, TableCell, TableRow } from "@/components/ui/table";
import { issueText } from "@/lib/issue-text";
import { money } from "@/lib/money";
import { monthLabel } from "@/lib/month";
import type { Payslip } from "@/lib/payroll-types";

const GROUPS: [string, string][] = [
  ["earning", "earnings"],
  ["deduction", "deductions"],
  ["employer", "employer"],
];

export function PayslipDialog({ slip, onClose }: { slip: Payslip | null; onClose: () => void }) {
  const t = useTranslations("payroll");
  const c = useTranslations("common");
  return (
    <Dialog open={slip !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>
            {slip?.employee_name} ({slip?.employee_code}) - {slip ? monthLabel(slip.month) : ""}
          </DialogTitle>
        </DialogHeader>
        {slip && (
          <div className="space-y-4">
            <p className="text-sm text-muted-foreground">
              {t("daysLine", { paid: slip.paid_days, total: slip.month_days, lop: slip.lop_days })}
            </p>
            {GROUPS.map(([kind, key]) => {
              const lines = slip.lines.filter((l) => l.kind === kind);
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
              <dd className="text-right">{money(slip.gross_earnings)}</dd>
              <dt>{t("deductions")}</dt>
              <dd className="text-right">{money(slip.total_deductions)}</dd>
              <dt className="font-semibold">{t("net")}</dt>
              <dd className="text-right font-semibold">{money(slip.net_pay)}</dd>
            </dl>
            {slip.warnings.length > 0 && (
              <ul className="list-disc space-y-1 pl-5 text-sm text-destructive">
                {slip.warnings.map((w, n) => (
                  <li key={n}>{issueText(w)}</li>
                ))}
              </ul>
            )}
          </div>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {c("cancel")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}