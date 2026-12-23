"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Lock, LockOpen, Pencil, Plus } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { FormField } from "@/components/form-field";
import { BulkUpload } from "@/components/bulk-upload";
import { NativeSelect } from "@/components/native-select";
import { api } from "@/lib/api";
import { useList } from "@/lib/crud";
import { employeeLabel, isExited } from "@/lib/employee-label";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import { toId } from "@/lib/ids";
import type { Employee, Id } from "@/lib/models";
import { canManage } from "@/lib/roles";
import { useMe } from "@/lib/use-me";

type Row = {
  id: Id;
  employee: Id;
  month: string;
  month_days: number;
  lop_days: string;
  overtime_hours: string;
  paid_days: string;
  suggested_lop_days: unknown;
  remarks: string;
  is_locked: boolean;
};

const schema = z.object({
  employee: z.string(),
  lop_days: z.string().trim().regex(/^\d+(\.[05])?$/),
  overtime_hours: z.string().trim().regex(/^\d+(\.\d)?$/),
  remarks: z.string().trim(),
});
type Values = z.infer<typeof schema>;
const EMPTY: Values = { employee: "", lop_days: "0", overtime_hours: "0", remarks: "" };

export function MonthlyAttendance() {
  const t = useTranslations("attendance.monthly");
  const c = useTranslations("common");
  const qc = useQueryClient();
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;

  const [month, setMonth] = useState(() => new Date().toLocaleDateString("en-CA").slice(0, 7));
  const valid = /^\d{4}-\d{2}$/.test(month);
  const monthDate = `${month}-01`;
  const monthDays = valid ? new Date(Number(month.slice(0, 4)), Number(month.slice(5, 7)), 0).getDate() : 31;

  const rowsQ = useQuery({
    queryKey: ["attendance/monthly", monthDate],
    enabled: valid,
    queryFn: () => api<Row[]>(`attendance/monthly?month=${monthDate}`),
  });
  const employees = useList<Employee>("employees");

  const [editing, setEditing] = useState<Row | "new" | null>(null);
  const [confirm, setConfirm] = useState<"lock" | "unlock" | null>(null);
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: EMPTY });
  const errors = form.formState.errors;
  const req = c("required");

  const refresh = () => qc.invalidateQueries({ queryKey: ["attendance/monthly"] });
  const save = useMutation({
    mutationFn: ({ id, data }: { id?: Id; data: Record<string, unknown> }) =>
      id === undefined
        ? api<Row>("attendance/monthly", { method: "POST", json: data })
        : api<Row>(`attendance/monthly/${id}`, { method: "PATCH", json: data }),
    onSuccess: refresh,
  });
  const setLock = useMutation({
    mutationFn: (action: "lock" | "unlock") =>
      api<Record<string, number>>(`attendance/monthly/${action}`, { method: "POST", json: { month: monthDate } }),
    onSuccess: refresh,
  });

  const rows = rowsQ.data ?? [];
  const names = new Map((employees.data ?? []).map((e) => [String(e.id), employeeLabel(e)]));
  const nameOf = (id: Id) => names.get(String(id)) ?? String(id);
  const lockedCount = rows.filter((r) => r.is_locked).length;
  const state = rows.length === 0 ? "none" : lockedCount === rows.length ? "locked" : lockedCount === 0 ? "open" : "partial";

  const taken = new Set(rows.map((r) => String(r.employee)));
  const eligible = (employees.data ?? []).filter((e) => !isExited(e) && !taken.has(String(e.id)));

  function openForm(item: Row | "new") {
    form.reset(
      item === "new"
        ? EMPTY
        : {
            employee: String(item.employee),
            lop_days: item.lop_days,
            overtime_hours: item.overtime_hours,
            remarks: item.remarks,
          },
    );
    setEditing(item);
  }

  async function onSubmit(values: Values) {
    const isNew = editing === "new";
    if (isNew && !values.employee) {
      form.setError("employee", { message: req });
      return;
    }
    // The database rejects LOP above the days in the month, so check here first.
    if (Number(values.lop_days) > monthDays) {
      form.setError("lop_days", { message: t("lopTooHigh", { days: monthDays }) });
      return;
    }
    const common = { lop_days: values.lop_days, overtime_hours: values.overtime_hours, remarks: values.remarks };
    try {
      await save.mutateAsync({
        id: editing !== null && editing !== "new" ? editing.id : undefined,
        data: isNew ? { employee: toId(values.employee), month: monthDate, ...common } : common,
      });
      toast.success(c("saved"));
      setEditing(null);
    } catch (e) {
      handleSaveError(form, e);
    }
  }

  async function runLock() {
    if (!confirm) return;
    try {
      await setLock.mutateAsync(confirm);
      toast.success(confirm === "lock" ? t("locked") : t("unlocked"));
    } catch (e) {
      toast.error(describeError(e));
    } finally {
      setConfirm(null);
    }
  }

  const suggested = editing !== null && editing !== "new" ? String(editing.suggested_lop_days ?? "") : "";
  const canUseSuggested = /^\d+(\.[05])?$/.test(suggested);

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle>{t("title")}</CardTitle>
          <div className="flex flex-wrap items-center gap-2">
            <Input
              type="month"
              aria-label={t("month")}
              className="w-40"
              value={month}
              onChange={(e) => setMonth(e.target.value)}
            />
            {writable && valid && (
              <>
                {lockedCount > 0 && (
                  <Button size="sm" variant="outline" onClick={() => setConfirm("unlock")}>
                    <LockOpen className="size-4" />
                    {t("unlock")}
                  </Button>
                )}
                {rows.length > 0 && lockedCount < rows.length && (
                  <Button size="sm" variant="outline" onClick={() => setConfirm("lock")}>
                    <Lock className="size-4" />
                    {t("lock")}
                  </Button>
                )}
                <BulkUpload month={monthDate} monthLabel={month} />
                <Button size="sm" onClick={() => openForm("new")}>
                  <Plus className="size-4" />
                  {c("add")}
                </Button>
              </>
            )}
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          {!valid ? (
            <p className="text-sm text-muted-foreground">{t("pickMonth")}</p>
          ) : rowsQ.isPending || employees.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : rowsQ.isError || employees.isError ? (
            <p className="text-sm text-destructive">{describeError(rowsQ.error ?? employees.error)}</p>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
                <span>{t("daysInMonth", { days: monthDays })}</span>
                {state !== "none" && (
                  <Badge variant={state === "locked" ? "secondary" : "outline"}>{t(`state.${state}`)}</Badge>
                )}
              </div>
              {rows.length === 0 ? (
                <p className="text-sm text-muted-foreground">{t("none")}</p>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>{t("employee")}</TableHead>
                      <TableHead className="text-right">{t("lop")}</TableHead>
                      <TableHead className="text-right">{t("paidDays")}</TableHead>
                      <TableHead className="text-right">{t("overtime")}</TableHead>
                      <TableHead className="text-right">{t("suggested")}</TableHead>
                      <TableHead>{t("remarks")}</TableHead>
                      {writable && <TableHead className="w-16 text-right">{c("actions")}</TableHead>}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((r) => (
                      <TableRow key={r.id}>
                        <TableCell className="font-medium">
                          {nameOf(r.employee)} {r.is_locked && <Lock className="ml-1 inline size-3" />}
                        </TableCell>
                        <TableCell className="text-right">{r.lop_days}</TableCell>
                        <TableCell className="text-right">{r.paid_days}</TableCell>
                        <TableCell className="text-right">{r.overtime_hours}</TableCell>
                        <TableCell className="text-right">{String(r.suggested_lop_days ?? "-")}</TableCell>
                        <TableCell className="max-w-48 truncate">{r.remarks || "-"}</TableCell>
                        {writable && (
                          <TableCell className="text-right">
                            <Button
                              variant="ghost"
                              size="sm"
                              aria-label={c("edit")}
                              disabled={r.is_locked}
                              onClick={() => openForm(r)}
                            >
                              <Pencil className="size-4" />
                            </Button>
                          </TableCell>
                        )}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </>
          )}
        </CardContent>
      </Card>

      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{editing === "new" ? t("addTitle") : t("editTitle")}</DialogTitle>
          </DialogHeader>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4" noValidate>
            {editing === "new" ? (
              <FormField
                id="at-employee"
                label={t("employee")}
                hint={eligible.length === 0 ? t("noEmployees") : undefined}
                error={fieldError(errors.employee, req)}
              >
                <NativeSelect id="at-employee" {...form.register("employee")}>
                  <option value="">{c("choose")}</option>
                  {eligible.map((e) => (
                    <option key={e.id} value={String(e.id)}>
                      {employeeLabel(e)}
                    </option>
                  ))}
                </NativeSelect>
              </FormField>
            ) : (
              editing !== null && <p className="text-sm font-medium">{nameOf(editing.employee)}</p>
            )}
            <FormField
              id="at-lop"
              label={t("lop")}
              hint={t("lopHint", { days: monthDays })}
              error={fieldError(errors.lop_days, req, t("invalidLop"))}
            >
              <Input id="at-lop" inputMode="decimal" {...form.register("lop_days")} />
            </FormField>
            {canUseSuggested && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => form.setValue("lop_days", suggested, { shouldValidate: true })}
              >
                {t("useSuggested", { value: suggested })}
              </Button>
            )}
            <FormField
              id="at-ot"
              label={t("overtime")}
              hint={t("overtimeHint")}
              error={fieldError(errors.overtime_hours, req, t("invalidOvertime"))}
            >
              <Input id="at-ot" inputMode="decimal" {...form.register("overtime_hours")} />
            </FormField>
            <FormField id="at-remarks" label={t("remarks")} error={fieldError(errors.remarks, req)}>
              <Input id="at-remarks" {...form.register("remarks")} />
            </FormField>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setEditing(null)}>
                {c("cancel")}
              </Button>
              <Button type="submit" disabled={form.formState.isSubmitting}>
                {c("save")}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={confirm !== null} onOpenChange={(open) => !open && setConfirm(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{confirm === "unlock" ? t("unlockTitle") : t("lockTitle")}</DialogTitle>
          </DialogHeader>
          <p className="text-sm">{confirm === "unlock" ? t("unlockText", { month }) : t("lockText", { month })}</p>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirm(null)}>
              {c("cancel")}
            </Button>
            <Button onClick={runLock} disabled={setLock.isPending}>
              {confirm === "unlock" ? t("unlock") : t("lock")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}