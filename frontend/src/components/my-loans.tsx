"use client";

import { useTranslations } from "next-intl";
import { useQuery } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { LoanSchedule, LoanStatusBadge } from "@/components/loan-parts";
import { api } from "@/lib/api";
import { describeError } from "@/lib/errors";
import { money } from "@/lib/money";
import { monthLabel } from "@/lib/month";
import type { Loan } from "@/lib/payroll-types";

export function MyLoans() {
  const t = useTranslations("loans");
  const m = useTranslations("myLoans");
  const q = useQuery({ queryKey: ["payroll/loans", "mine"], queryFn: () => api<Loan[]>("payroll/loans") });

  if (q.isPending) return <Skeleton className="h-40 w-full" />;
  if (q.isError) return <p className="text-sm text-destructive">{describeError(q.error)}</p>;

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{m("title")}</h1>
      <p className="text-xs text-muted-foreground">{m("hint")}</p>
      {q.data.length === 0 ? (
        <p className="text-sm">{m("none")}</p>
      ) : (
        q.data.map((l) => (
          <Card key={l.id}>
            <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
              <CardTitle>
                {t(`kinds.${l.kind}`)} - {money(l.principal)}
              </CardTitle>
              <LoanStatusBadge status={l.status} />
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-4">
                {[
                  [t("emi"), money(l.emi)],
                  [t("recovered"), money(l.recovered)],
                  [t("outstanding"), money(l.outstanding)],
                  [t("firstMonth"), monthLabel(l.start_month)],
                ].map(([name, value]) => (
                  <div key={name}>
                    <p className="text-xs text-muted-foreground">{name}</p>
                    <p className="text-sm font-medium">{value}</p>
                  </div>
                ))}
              </div>
              {l.purpose && <p className="text-sm">{l.purpose}</p>}
              <LoanSchedule loan={l} />
            </CardContent>
          </Card>
        ))
      )}
    </div>
  );
}