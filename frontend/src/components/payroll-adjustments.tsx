"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { FormField } from "@/components/form-field";
import { AdjustmentUpload } from "@/components/adjustment-upload";
import { NativeSelect } from "@/components/native-select";
import { api } from "@/lib/api";
import { useChoices } from "@/lib/choices";
import { useList, useRemove, useSave } from "@/lib/crud";
import { employeeLabel, isExited } from "@/lib/employee-label";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import { toId } from "@/lib/ids";
import { money } from "@/lib/money";
import { monthLabel } from "@/lib/month";
import type { PayrollAdjustment, PayrollRun } from "@/lib/payroll-types";
import { canManage } from "@/lib/roles";
import { MONEY_RE } from "@/lib/tax";
import { useEmployeeNames } from "@/lib/use-employees";
import { useMe } from "@/lib/use-me";

const PATH = "payroll/adjustments";
const KNOWN = ["bonus", "arrears", "overtime", "reimbursement", "other_earning", "advance_recovery", "other_deduction"];
const DEDUCTIONS = ["advance_recovery", "other_deduction"];
const CLOSED = ["approved", "locked"];

const schema = z.object({
  employee: z.string().min(1),
  month: z.string().min(1),
  kind: z.string().min(1),
  amount: z.string().trim().regex(MONEY_RE),
  is_taxable: z.boolean(),
  note: z.string().trim(),
});
type Values = z.infer<typeof schema>;

const thisMonth = () => new Date().toLocaleDateString("en-CA").slice(0, 7);
const emptyValues = (): Values => ({ employee: "", month: thisMonth(), kind: "", amount: "", is_taxable: true, note: "" });
const toPaise = (s: string) => Math.round(Number(s) * 100);
const fromPaise = (p: number) => (p / 100).toFixed(2);

export function PayrollAdjustments() {
  const t = useTranslations("payrollAdjustments");
  const c = useTranslations("common");
  const qc = useQueryClient();
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;
  const { employees, nameOf } = useEmployeeNames();
  const save = useSave<PayrollAdjustment>(PATH);
  const remove = useRemove(PATH);
  const choices = useChoices(PATH, writable);
  const kinds = choices.data?.kind ?? [];
  const kindLabel = (v: string) => (KNOWN.includes(v) ? t(`kinds.${v}`) : kinds.find((k) => k.value === v)?.label ?? v);

  const runs = useList<PayrollRun>("payroll/runs");
  const closedMonths = new Set((runs.data ?? []).filter((r) => CLOSED.includes(r.status)).map((r) => r.month.slice(0, 7)));

  const [month, setMonth] = useState(thisMonth());
  const [emp, setEmp] = useState("");
  const list = useQuery({
    queryKey: [PATH, month, emp],
    queryFn: () => {
      const q = [month && `month=${month}-01`, emp && `employee=${emp}`].filter(Boolean).join("&");
      return api<PayrollAdjustment[]>(q ? `${PATH}?${q}` : PATH);
    },
  });

  const [editing, setEditing] = useState<PayrollAdjustment | "new" | null>(null);
  const [deleting, setDeleting] = useState<PayrollAdjustment | null>(null);
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: emptyValues() });
  const errors = form.formState.errors;
  const req = c("required");
  const kind = form.watch("kind");
  const isDeduction = DEDUCTIONS.includes(kind);
  const editingItem = editing !== null && editing !== "new" ? editing : null;

  function openForm(item: PayrollAdjustment | "new") {
    form.reset(
      item === "new"
        ? { ...emptyValues(), month: month || thisMonth(), employee: emp }
        : {
            employee: String(item.employee),
            month: item.month.slice(0, 7),
            kind: item.kind,
            amount: item.amount,
            is_taxable: item.is_taxable,
            note: item.note,
          },
    );
    setEditing(item);
  }

  function refreshRuns() {
    // a calculated run goes back to draft when an adjustment changes
    qc.invalidateQueries({ queryKey: ["payroll/runs"] });
  }

  async function onSubmit(v: Values) {
    if (closedMonths.has(v.month)) {
      form.setError("month", { message: t("closedMonth", { month: monthLabel(`${v.month}-01`) }) });
      return;
    }
    try {
      await save.mutateAsync({
        id: editingItem ? editingItem.id : undefined,
        data: {
          employee: toId(v.employee),
          month: `${v.month}-01`,
          kind: v.kind,
          amount: v.amount,
          is_taxable: DEDUCTIONS.includes(v.kind) ? false : v.is_taxable,
          note: v.note,
        },
      });
      toast.success(c("saved"));
      setEditing(null);
      refreshRuns();
    } catch (e) {
      handleSaveError(form, e);
    }
  }

  async function confirmDelete() {
    if (!deleting) return;
    try {
      await remove.mutateAsync(deleting.id);
      toast.success(c("deleted"));
      refreshRuns();
    } catch (e) {
      toast.error(describeError(e));
    } finally {
      setDeleting(null);
    }
  }

  const rows = list.data ?? [];
  const earnings = rows.filter((a) => !DEDUCTIONS.includes(a.kind)).reduce((n, a) => n + toPaise(a.amount), 0);
  const deductions = rows.filter((a) => DEDUCTIONS.includes(a.kind)).reduce((n, a) => n + toPaise(a.amount), 0);
  const filterClosed = month !== "" && closedMonths.has(month);

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle>{t("title")}</CardTitle>
          <div className="flex flex-wrap items-center gap-2">
            <Input type="month" aria-label={t("month")} className="w-40" value={month} onChange={(e) => setMonth(e.target.value)} />
            {writable && <AdjustmentUpload defaultMonth={month} />}
            <NativeSelect aria-label={t("employee")} value={emp} onChange={(e) => setEmp(e.target.value)}>
              <option value="">{t("allEmployees")}</option>
              {employees.map((e) => (
                <option key={e.id} value={String(e.id)}>
                  {nameOf(e.id)}
                </option>
              ))}
            </NativeSelect>
            {writable && (
              <Button size="sm" onClick={() => openForm("new")}>
                <Plus className="size-4" />
                {c("add")}
              </Button>
            )}
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-xs text-muted-foreground">{t("hint")}</p>
          {filterClosed && <p className="text-sm text-destructive">{t("closedMonth", { month: monthLabel(`${month}-01`) })}</p>}
          {list.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : list.isError ? (
            <p className="text-sm text-destructive">{describeError(list.error)}</p>
          ) : rows.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("none")}</p>
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>{t("month")}</TableHead>
                    <TableHead>{t("employee")}</TableHead>
                    <TableHead>{t("kind")}</TableHead>
                    <TableHead className="text-right">{t("amount")}</TableHead>
                    <TableHead>{t("taxTreatment")}</TableHead>
                    <TableHead>{t("note")}</TableHead>
                    {writable && <TableHead className="w-28 text-right">{c("actions")}</TableHead>}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((a) => {
                    const closed = closedMonths.has(a.month.slice(0, 7));
                    return (
                      <TableRow key={a.id}>
                        <TableCell>{monthLabel(a.month)}</TableCell>
                        <TableCell className="font-medium">
                          {a.employee_code} {a.employee_name}
                        </TableCell>
                        <TableCell>{kindLabel(a.kind)}</TableCell>
                        <TableCell className="text-right">{money(a.amount)}</TableCell>
                        <TableCell>{DEDUCTIONS.includes(a.kind) ? "-" : a.is_taxable ? t("taxable") : t("nonTaxable")}</TableCell>
                        <TableCell className="max-w-48 truncate">{a.note || "-"}</TableCell>
                        {writable && (
                          <TableCell className="text-right">
                            <Button variant="ghost" size="sm" aria-label={c("edit")} disabled={closed} onClick={() => openForm(a)}>
                              <Pencil className="size-4" />
                            </Button>
                            <Button variant="ghost" size="sm" aria-label={c("delete")} disabled={closed} onClick={() => setDeleting(a)}>
                              <Trash2 className="size-4" />
                            </Button>
                          </TableCell>
                        )}
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
              <p className="text-sm text-muted-foreground">
                {t("earnings")}: {money(fromPaise(earnings))} | {t("deductions")}: {money(fromPaise(deductions))}
              </p>
            </>
          )}
        </CardContent>
      </Card>

      <Dialog open={editing !== null} onOpenChange={(o) => !o && setEditing(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{editing === "new" ? t("addTitle") : t("editTitle")}</DialogTitle>
          </DialogHeader>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4" noValidate>
            {editingItem ? (
              <div className="space-y-1 text-sm">
                <p className="font-medium">
                  {editingItem.employee_code} {editingItem.employee_name} | {monthLabel(editingItem.month)}
                </p>
                <p className="text-xs text-muted-foreground">{t("fixedHint")}</p>
              </div>
            ) : (
              <>
                <FormField id="pa-employee" label={t("employee")} error={fieldError(errors.employee, req)}>
                  <NativeSelect id="pa-employee" {...form.register("employee")}>
                    <option value="">{c("choose")}</option>
                    {employees
                      .filter((e) => !isExited(e))
                      .map((e) => (
                        <option key={e.id} value={String(e.id)}>
                          {employeeLabel(e)}
                        </option>
                      ))}
                  </NativeSelect>
                </FormField>
                <FormField id="pa-month" label={t("month")} hint={t("monthHint")} error={fieldError(errors.month, req)}>
                  <Input id="pa-month" type="month" {...form.register("month")} />
                </FormField>
              </>
            )}
            <FormField id="pa-kind" label={t("kind")} error={fieldError(errors.kind, req)}>
              <NativeSelect
                id="pa-kind"
                disabled={choices.isPending}
                {...form.register("kind", { onChange: (e) => form.setValue("is_taxable", e.target.value !== "reimbursement") })}
              >
                <option value="">{choices.isPending ? c("loading") : c("choose")}</option>
                {kinds.map((k) => (
                  <option key={k.value} value={k.value}>
                    {kindLabel(k.value)}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="pa-amount" label={t("amount")} error={fieldError(errors.amount, req, t("invalidAmount"))}>
              <Input id="pa-amount" inputMode="decimal" {...form.register("amount")} />
            </FormField>
            {kind !== "" && !isDeduction && (
              <FormField id="pa-taxable" label={t("taxTreatment")} hint={t("taxableHelp")}>
                <label className="flex items-center gap-2 text-sm">
                  <input id="pa-taxable" type="checkbox" className="size-4" {...form.register("is_taxable")} />
                  {t("taxableCheck")}
                </label>
              </FormField>
            )}
            <FormField id="pa-note" label={t("note")} error={fieldError(errors.note, req)}>
              <Input id="pa-note" {...form.register("note")} />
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

      <Dialog open={deleting !== null} onOpenChange={(o) => !o && setDeleting(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("deleteTitle")}</DialogTitle>
          </DialogHeader>
          <p className="text-sm">
            {c("confirmDelete", {
              name: deleting ? `${kindLabel(deleting.kind)} ${money(deleting.amount)} - ${deleting.employee_name}` : "",
            })}
          </p>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDeleting(null)}>
              {c("cancel")}
            </Button>
            <Button variant="destructive" onClick={confirmDelete} disabled={remove.isPending}>
              {c("delete")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}