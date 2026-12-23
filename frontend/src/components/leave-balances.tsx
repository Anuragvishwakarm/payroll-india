"use client";

import { useState } from "react";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Gift } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api } from "@/lib/api";
import { useList } from "@/lib/crud";
import { describeError } from "@/lib/errors";
import { leaveYearFor, type LeaveBalance, type LeaveType } from "@/lib/leave-models";
import { canManage } from "@/lib/roles";
import { useMe } from "@/lib/use-me";
import { useEmployeeNames } from "@/lib/use-employees";

export function LeaveBalances() {
  const t = useTranslations("attendance.balances");
  const c = useTranslations("common");
  const qc = useQueryClient();
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;
  const { staff, nameOf } = useEmployeeNames();

  const list = useList<LeaveBalance>("attendance/leave-balances");
  const types = useList<LeaveType>("attendance/leave-types");
  const [year, setYear] = useState(String(leaveYearFor()));
  const [search, setSearch] = useState("");
  const [granting, setGranting] = useState(false);

  const grant = useMutation({
    mutationFn: (y: number) =>
      api<{ created: number }>("attendance/leave-balances/grant", { method: "POST", json: { leave_year: y } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["attendance/leave-balances"] }),
  });

  async function onGrant() {
    try {
      const res = await grant.mutateAsync(Number(year));
      toast.success(t("granted", { count: res.created }));
      setGranting(false);
    } catch (e) {
      toast.error(describeError(e));
    }
  }

  const typeName = (id: unknown) => types.data?.find((x) => String(x.id) === String(id))?.name ?? String(id);
  const rows = (list.data ?? [])
    .filter((b) => String(b.leave_year) === year)
    .filter((b) => !search || nameOf(b.employee).toLowerCase().includes(search.toLowerCase()));
  const validYear = /^\d{4}$/.test(year);

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle>{t("title")}</CardTitle>
          <div className="flex flex-wrap items-center gap-2">
            <Input
              type="number"
              aria-label={t("year")}
              className="w-28"
              value={year}
              onChange={(e) => setYear(e.target.value)}
            />
            {staff && (
              <Input
                aria-label={t("search")}
                placeholder={t("search")}
                className="w-48"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            )}
            {writable && (
              <Button size="sm" disabled={!validYear} onClick={() => setGranting(true)}>
                <Gift className="size-4" />
                {t("grant")}
              </Button>
            )}
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-xs text-muted-foreground">{t("yearHint", { year, next: Number(year) + 1 })}</p>
          {list.isPending || types.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : list.isError || types.isError ? (
            <p className="text-sm text-destructive">{describeError(list.error ?? types.error)}</p>
          ) : rows.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("none")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  {staff && <TableHead>{t("employee")}</TableHead>}
                  <TableHead>{t("type")}</TableHead>
                  <TableHead className="text-right">{t("opening")}</TableHead>
                  <TableHead className="text-right">{t("credited")}</TableHead>
                  <TableHead className="text-right">{t("used")}</TableHead>
                  <TableHead className="text-right">{t("available")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((b) => (
                  <TableRow key={b.id}>
                    {staff && <TableCell className="font-medium">{nameOf(b.employee)}</TableCell>}
                    <TableCell>{typeName(b.leave_type)}</TableCell>
                    <TableCell className="text-right">{b.opening}</TableCell>
                    <TableCell className="text-right">{b.credited}</TableCell>
                    <TableCell className="text-right">{b.used}</TableCell>
                    <TableCell className="text-right font-medium">{b.available}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Dialog open={granting} onOpenChange={(open) => !open && setGranting(false)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("grantTitle", { year })}</DialogTitle>
          </DialogHeader>
          <p className="text-sm">{t("grantText", { year, next: Number(year) + 1 })}</p>
          <DialogFooter>
            <Button variant="outline" onClick={() => setGranting(false)}>
              {c("cancel")}
            </Button>
            <Button onClick={onGrant} disabled={grant.isPending}>
              {t("grant")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}