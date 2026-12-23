"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { RunStatusBadge } from "@/components/run-status-badge";
import { api } from "@/lib/api";
import { useList } from "@/lib/crud";
import { describeError } from "@/lib/errors";
import { money } from "@/lib/money";
import { dateTime, monthLabel } from "@/lib/month";
import { canPrepare } from "@/lib/payroll-roles";
import type { PayrollRun } from "@/lib/payroll-types";
import { useMe } from "@/lib/use-me";

export function PayrollRuns() {
  const t = useTranslations("payroll");
  const router = useRouter();
  const qc = useQueryClient();
  const { data: me } = useMe();
  const prepare = me ? canPrepare(me.role) : false;

  const list = useList<PayrollRun>("payroll/runs");
  const [month, setMonth] = useState(() => new Date().toLocaleDateString("en-CA").slice(0, 7));

  const create = useMutation({
    mutationFn: (m: string) => api<PayrollRun>("payroll/runs", { method: "POST", json: { month: `${m}-01` } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["payroll/runs"] }),
  });

  async function onCreate() {
    if (!/^\d{4}-\d{2}$/.test(month)) {
      toast.error(t("pickMonth"));
      return;
    }
    try {
      const run = await create.mutateAsync(month);
      toast.success(t("created"));
      router.push(`/payroll/${run.id}`);
    } catch (e) {
      toast.error(describeError(e));
    }
  }

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
        <CardTitle>{t("runs")}</CardTitle>
        {prepare && (
          <div className="flex items-center gap-2">
            <Input
              type="month"
              aria-label={t("month")}
              className="w-40"
              value={month}
              onChange={(e) => setMonth(e.target.value)}
            />
            <Button size="sm" onClick={onCreate} disabled={create.isPending}>
              <Plus className="size-4" />
              {t("createRun")}
            </Button>
          </div>
        )}
      </CardHeader>
      <CardContent>
        {list.isPending ? (
          <Skeleton className="h-24 w-full" />
        ) : list.isError ? (
          <p className="text-sm text-destructive">{describeError(list.error)}</p>
        ) : list.data.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("noRuns")}</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{t("month")}</TableHead>
                <TableHead>{t("statusLabel")}</TableHead>
                <TableHead className="text-right">{t("payslips")}</TableHead>
                <TableHead className="text-right">{t("net")}</TableHead>
                <TableHead>{t("calculatedAt")}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {list.data.map((r) => (
                <TableRow key={r.id}>
                  <TableCell>
                    <Link href={`/payroll/${r.id}`} className="font-medium hover:underline">
                      {monthLabel(r.month)}
                    </Link>
                  </TableCell>
                  <TableCell>
                    <RunStatusBadge status={r.status} />
                  </TableCell>
                  <TableCell className="text-right">{r.totals?.payslips ?? 0}</TableCell>
                  <TableCell className="text-right">{money(r.totals?.net)}</TableCell>
                  <TableCell>{dateTime(r.calculated_at)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}