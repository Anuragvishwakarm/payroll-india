"use client";

import { useTranslations } from "next-intl";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { money } from "@/lib/money";
import { monthLabel } from "@/lib/month";
import type { Loan, LoanInstallment } from "@/lib/payroll-types";

const thisMonth = () => new Date().toLocaleDateString("en-CA").slice(0, 7);

/** A scheduled EMI whose month has passed was not deducted: shown as overdue. */
export function instStatus(i: LoanInstallment): string {
  return i.status === "scheduled" && i.month.slice(0, 7) < thisMonth() ? "overdue" : i.status;
}

export function LoanStatusBadge({ status }: { status: string }) {
  const t = useTranslations("loans");
  const variant = status === "cancelled" ? "destructive" : status === "approved" ? "secondary" : "outline";
  return <Badge variant={variant}>{t(`statuses.${status}`)}</Badge>;
}

export function LoanSchedule({ loan, onSkip }: { loan: Loan; onSkip?: (i: LoanInstallment) => void }) {
  const t = useTranslations("loans");
  const hasOverdue = loan.schedule.some((i) => instStatus(i) === "overdue");
  return (
    <div className="space-y-2">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>{t("month")}</TableHead>
            <TableHead className="text-right">{t("amount")}</TableHead>
            <TableHead>{t("status")}</TableHead>
            {onSkip && <TableHead className="w-24 text-right" />}
          </TableRow>
        </TableHeader>
        <TableBody>
          {loan.schedule.map((i) => {
            const s = instStatus(i);
            return (
              <TableRow key={i.id}>
                <TableCell>{monthLabel(i.month)}</TableCell>
                <TableCell className="text-right">{money(i.amount)}</TableCell>
                <TableCell>
                  <Badge variant={s === "overdue" ? "destructive" : s === "deducted" || s === "settled" ? "secondary" : "outline"}>
                    {t(`instStatus.${s}`)}
                  </Badge>
                  {i.skip_reason && <span className="block text-xs text-muted-foreground">{i.skip_reason}</span>}
                </TableCell>
                {onSkip && (
                  <TableCell className="text-right">
                    {i.status === "scheduled" && (
                      <Button variant="ghost" size="sm" onClick={() => onSkip(i)}>
                        {t("actions.skip")}
                      </Button>
                    )}
                  </TableCell>
                )}
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
      {hasOverdue && <p className="text-xs text-muted-foreground">{t("overdueHint")}</p>}
    </div>
  );
}