"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { RunStatusBadge } from "@/components/run-status-badge";
import { SettlementFormDialog } from "@/components/settlement-form";
import { useChoices } from "@/lib/choices";
import { useList } from "@/lib/crud";
import { describeError } from "@/lib/errors";
import { money } from "@/lib/money";
import { dateTime } from "@/lib/month";
import { canPrepare } from "@/lib/payroll-roles";
import type { Settlement } from "@/lib/settlement-types";
import { useMe } from "@/lib/use-me";

export function SettlementsList() {
  const t = useTranslations("settlements");
  const router = useRouter();
  const { data: me } = useMe();
  const prepare = me ? canPrepare(me.role) : false;
  const list = useList<Settlement>("settlements/records");
  const choices = useChoices("settlements/records", prepare);
  const reasonLabel = (v: string) => choices.data?.exit_reason?.find((r) => r.value === v)?.label ?? v;
  const [creating, setCreating] = useState(false);

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>{t("title")}</CardTitle>
          {prepare && (
            <Button size="sm" onClick={() => setCreating(true)}>
              <Plus className="size-4" />
              {t("create")}
            </Button>
          )}
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-xs text-muted-foreground">{t("hint")}</p>
          {list.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : list.isError ? (
            <p className="text-sm text-destructive">{describeError(list.error)}</p>
          ) : list.data.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("none")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("employee")}</TableHead>
                  <TableHead>{t("reason")}</TableHead>
                  <TableHead>{t("exitDate")}</TableHead>
                  <TableHead>{t("statusLabel")}</TableHead>
                  <TableHead className="text-right">{t("netPayable")}</TableHead>
                  <TableHead>{t("calculatedAt")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {list.data.map((s) => (
                  <TableRow key={s.id}>
                    <TableCell>
                      <Link href={`/settlements/${s.id}`} className="font-medium hover:underline">
                        {s.employee_name}
                      </Link>{" "}
                      <span className="text-muted-foreground">({s.employee_code})</span>
                    </TableCell>
                    <TableCell>{reasonLabel(s.exit_reason)}</TableCell>
                    <TableCell>{s.exit_date ?? "-"}</TableCell>
                    <TableCell>
                      <RunStatusBadge status={s.status} />
                    </TableCell>
                    <TableCell className="text-right">{s.status === "draft" ? "-" : money(s.net_payable)}</TableCell>
                    <TableCell>{dateTime(s.calculated_at)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
      <SettlementFormDialog
        open={creating}
        onClose={() => setCreating(false)}
        onSaved={(s) => router.push(`/settlements/${s.id}`)}
      />
    </>
  );
}