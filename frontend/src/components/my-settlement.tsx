"use client";

import { useState } from "react";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { RunStatusBadge } from "@/components/run-status-badge";
import { api, download } from "@/lib/api";
import { describeError } from "@/lib/errors";
import { money } from "@/lib/money";
import type { Settlement } from "@/lib/settlement-types";

type Line = { kind: string; code: string; name: string; amount: string };
type Mine = {
  id: number | string;
  status: Settlement["status"];
  exit_reason: string;
  exit_reason_label: string;
  exit_date: string | null;
  gross_earnings: string;
  total_deductions: string;
  net_payable: string;
  lines: Line[];
};

function day(iso: string | null): string {
  if (!iso) return "-";
  return new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-IN", { timeZone: "UTC", day: "2-digit", month: "short", year: "numeric" });
}

function Section({ title, lines, total, totalLabel }: { title: string; lines: Line[]; total: string; totalLabel: string }) {
  const t = useTranslations("mySettlement");
  if (lines.length === 0) return null;
  return (
    <div className="space-y-2">
      <h3 className="text-sm font-semibold">{title}</h3>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>{t("item")}</TableHead>
            <TableHead className="text-right">{t("amount")}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {lines.map((l, n) => (
            <TableRow key={`${l.code}-${n}`}>
              <TableCell>{l.name}</TableCell>
              <TableCell className="text-right">{money(l.amount)}</TableCell>
            </TableRow>
          ))}
          <TableRow>
            <TableCell className="font-medium">{totalLabel}</TableCell>
            <TableCell className="text-right font-medium">{money(total)}</TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </div>
  );
}

export function MySettlement() {
  const t = useTranslations("mySettlement");
  const [busy, setBusy] = useState(false);
  const q = useQuery({ queryKey: ["me/settlement"], queryFn: () => api<Mine[]>("me/settlement") });

  async function getPdf() {
    setBusy(true);
    try {
      await download("me/settlement/statement-pdf", "settlement-statement.pdf");
    } catch (e) {
      toast.error(describeError(e));
    } finally {
      setBusy(false);
    }
  }

  if (q.isPending) return <Skeleton className="h-40 w-full" />;
  if (q.isError) return <p className="text-sm text-destructive">{describeError(q.error)}</p>;
  const s = q.data[0];

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
        <CardTitle>{t("title")}</CardTitle>
        {s && (
          <Button size="sm" variant="outline" onClick={getPdf} disabled={busy}>
            <Download className="size-4" />
            {t("download")}
          </Button>
        )}
      </CardHeader>
      <CardContent className="space-y-4">
        {!s ? (
          <>
            <p className="text-sm">{t("none")}</p>
            <p className="text-xs text-muted-foreground">{t("hint")}</p>
          </>
        ) : (
          <>
            <div className="grid gap-3 sm:grid-cols-4">
              <div>
                <p className="text-xs text-muted-foreground">{t("status")}</p>
                <RunStatusBadge status={s.status} />
              </div>
              <div>
                <p className="text-xs text-muted-foreground">{t("exitDate")}</p>
                <p className="text-sm font-medium">{day(s.exit_date)}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">{t("reason")}</p>
                <p className="text-sm font-medium">{s.exit_reason_label}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">{t("netPayable")}</p>
                <p className="text-lg font-semibold">{money(s.net_payable)}</p>
              </div>
            </div>
            <Section title={t("earnings")} lines={s.lines.filter((l) => l.kind === "earning")} total={s.gross_earnings} totalLabel={t("grossTotal")} />
            <Section title={t("deductions")} lines={s.lines.filter((l) => l.kind === "deduction")} total={s.total_deductions} totalLabel={t("deductionsTotal")} />
            {Number(s.net_payable) < 0 && <p className="text-sm text-destructive">{t("recoverable")}</p>}
          </>
        )}
      </CardContent>
    </Card>
  );
}