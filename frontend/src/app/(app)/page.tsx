"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useQuery } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { RunStatusBadge } from "@/components/run-status-badge";
import { api } from "@/lib/api";
import { useList } from "@/lib/crud";
import { leaveYearFor, type LeaveBalance, type LeaveRequest, type LeaveType } from "@/lib/leave-models";
import { monthLabel } from "@/lib/month";
import { canApprove } from "@/lib/payroll-roles";
import type { PayrollRun } from "@/lib/payroll-types";
import type { Settlement } from "@/lib/settlement-types";
import { currentTaxYear, type Declaration } from "@/lib/tax";
import { displayName, useMe } from "@/lib/use-me";

type Loaded = { isPending: boolean; isError: boolean };

function shown(q: Loaded, value: number): string {
  return q.isPending ? "..." : q.isError ? "-" : String(value);
}

function Stat({ title, value, hint, href }: { title: string; value: ReactNode; hint?: ReactNode; href: string }) {
  return (
    <Link href={href} className="block rounded-xl hover:bg-muted/40">
      <Card className="h-full">
        <CardHeader>
          <CardTitle className="text-sm font-medium text-muted-foreground">{title}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-1">
          <div className="text-2xl font-semibold">{value}</div>
          {hint && <div className="text-xs text-muted-foreground">{hint}</div>}
        </CardContent>
      </Card>
    </Link>
  );
}

function EmployeesCard() {
  const t = useTranslations("dashboard");
  const q = useList<{ id: number | string; status: string }>("employees");
  const rows = q.data ?? [];
  const n = (s: string) => rows.filter((e) => e.status === s).length;
  return (
    <Stat
      href="/employees"
      title={t("employeesTitle")}
      value={shown(q, n("active") + n("on_notice"))}
      hint={t("employeesHint", { active: n("active"), notice: n("on_notice"), exited: n("exited") })}
    />
  );
}

function PayrollCard({ role }: { role: Parameters<typeof canApprove>[0] }) {
  const t = useTranslations("dashboard");
  const q = useList<PayrollRun>("payroll/runs");
  const runs = q.data ?? [];
  const latest = [...runs].sort((a, b) => b.month.localeCompare(a.month))[0];
  const waiting = runs.filter((r) => r.status === "calculated").length;
  return (
    <Stat
      href={latest ? `/payroll/${latest.id}` : "/payroll"}
      title={t("payrollTitle")}
      value={
        q.isPending ? (
          "..."
        ) : q.isError ? (
          "-"
        ) : latest ? (
          <span className="flex flex-wrap items-center gap-2 text-lg">
            {monthLabel(latest.month)} <RunStatusBadge status={latest.status} />
          </span>
        ) : (
          <span className="text-sm font-normal text-muted-foreground">{t("noRuns")}</span>
        )
      }
      hint={canApprove(role) && waiting > 0 ? t("waiting", { count: waiting }) : undefined}
    />
  );
}

function LeaveCard() {
  const t = useTranslations("dashboard");
  const q = useList<LeaveRequest>("attendance/leave-requests");
  const pending = (q.data ?? []).filter((r) => r.status === "pending").length;
  return <Stat href="/attendance" title={t("leaveTitle")} value={shown(q, pending)} hint={t("leaveHint")} />;
}

function TaxCard() {
  const t = useTranslations("dashboard");
  const year = String(currentTaxYear());
  // same query key and URL as the Tax screen, so the two share one cached result
  const q = useQuery({
    queryKey: ["tax/declarations", year, ""],
    queryFn: () => api<Declaration[]>(`tax/declarations?tax_year=${year}`),
  });
  const pending = (q.data ?? []).filter((d) => d.status === "pending").length;
  return <Stat href="/tax" title={t("taxTitle")} value={shown(q, pending)} hint={t("taxHint", { year })} />;
}

function SettlementsCard() {
  const t = useTranslations("dashboard");
  const q = useList<Settlement>("settlements/records");
  const open = (q.data ?? []).filter((s) => s.status !== "locked").length;
  return <Stat href="/settlements" title={t("settlementsTitle")} value={shown(q, open)} hint={t("settlementsHint")} />;
}

function AccessCard() {
  const t = useTranslations("dashboard");
  return <Stat href="/users" title={t("accessTitle")} value={<span className="text-lg">{t("manageUsers")}</span>} hint={t("accessHint")} />;
}

function MyOverview() {
  const t = useTranslations("dashboard");
  const n = useTranslations("nav");
  const b = useTranslations("attendance.balances");
  const profile = useList<{ id: number | string }>("employees");
  const balances = useList<LeaveBalance>("attendance/leave-balances");
  const types = useList<LeaveType>("attendance/leave-types");
  const requests = useList<LeaveRequest>("attendance/leave-requests");

  const year = leaveYearFor();
  const mine = (balances.data ?? []).filter((x) => x.leave_year === year);
  const typeName = (id: LeaveType["id"]) => types.data?.find((x) => x.id === id)?.name ?? String(id);
  const pending = (requests.data ?? []).filter((r) => r.status === "pending").length;
  const notLinked = profile.data !== undefined && profile.data.length === 0;

  return (
    <div className="space-y-4">
      {notLinked && (
        <Card className="border-destructive">
          <CardContent className="pt-6 text-sm text-destructive">{t("notLinked")}</CardContent>
        </Card>
      )}
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat href="/my/payslips" title={n("myPayslips")} value={<span className="text-lg">{t("open")}</span>} />
        <Stat href="/my/tax" title={n("myTax")} value={<span className="text-lg">{t("open")}</span>} />
        <Stat href="/attendance" title={n("myLeave")} value={shown(requests, pending)} hint={t("pendingMine")} />
      </div>
      <Card>
        <CardHeader>
          <CardTitle>{t("balancesTitle", { year, next: year + 1 })}</CardTitle>
        </CardHeader>
        <CardContent>
          {balances.isPending || types.isPending ? (
            <Skeleton className="h-16 w-full" />
          ) : mine.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("noBalances")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{b("type")}</TableHead>
                  <TableHead className="text-right">{b("used")}</TableHead>
                  <TableHead className="text-right">{b("available")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {mine.map((x) => (
                  <TableRow key={x.id}>
                    <TableCell>{typeName(x.leave_type)}</TableCell>
                    <TableCell className="text-right">{x.used}</TableCell>
                    <TableCell className="text-right font-medium">{x.available}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export default function DashboardPage() {
  const t = useTranslations();
  const { data: me } = useMe();
  if (!me) return null;

  const staff = me.role === "company_admin" || me.role === "hr";

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold">{t("dashboard.welcome", { name: displayName(me) })}</h1>
        <p className="text-sm text-muted-foreground">
          {me.company_name ?? "-"} | {t(`roles.${me.role}`)}
        </p>
      </div>
      {me.role === "employee" ? (
        <MyOverview />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <EmployeesCard />
          <PayrollCard role={me.role} />
          {staff && <LeaveCard />}
          <TaxCard />
          <SettlementsCard />
          {me.role === "company_admin" && <AccessCard />}
        </div>
      )}
    </div>
  );
}