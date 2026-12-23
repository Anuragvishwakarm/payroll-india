"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, Pencil, Plus, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { FormField } from "@/components/form-field";
import { StatementButtons } from "@/components/statement-buttons";
import { NativeSelect } from "@/components/native-select";
import { api } from "@/lib/api";
import { useRemove, useSave } from "@/lib/crud";
import { employeeLabel, isExited } from "@/lib/employee-label";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import { toId } from "@/lib/ids";
import type { Id } from "@/lib/models";
import { money } from "@/lib/money";
import { monthLabel } from "@/lib/month";
import type { ArrearsLine, ArrearsStatement } from "@/lib/payroll-types";
import type { EmployeeSalary } from "@/lib/salary-types";
import { MONEY_RE } from "@/lib/tax";
import { useEmployeeNames } from "@/lib/use-employees";
import { useMe } from "@/lib/use-me";

const PATH = "payroll/arrears";

const schema = z.object({
  employee: z.string().min(1),
  revision: z.string().min(1),
  pay_month: z.string().min(1),
});
type Values = z.infer<typeof schema>;

const nextMonth = () => {
  const d = new Date();
  d.setDate(1);
  d.setMonth(d.getMonth() + 1);
  return d.toLocaleDateString("en-CA").slice(0, 7);
};
const emptyValues = (employee = ""): Values => ({ employee, revision: "", pay_month: nextMonth() });

const lineSchema = z.object({ amount: z.string().trim().regex(MONEY_RE), included: z.boolean() });
type LineValues = z.infer<typeof lineSchema>;

type Confirm = "calculate" | "post" | "delete";

function StatusBadge({ status }: { status: string }) {
  const t = useTranslations("arrears");
  return <Badge variant={status === "posted" ? "secondary" : "outline"}>{t(`statuses.${status}`)}</Badge>;
}

export function ArrearsStatements() {
  const t = useTranslations("arrears");
  const c = useTranslations("common");
  const qc = useQueryClient();
  const { data: me } = useMe();
  const canPrepare = me?.role === "company_admin" || me?.role === "hr";
  const canApprove = me?.role === "company_admin" || me?.role === "finance";
  const { employees, nameOf } = useEmployeeNames();
  const save = useSave<ArrearsStatement>(PATH);
  const remove = useRemove(PATH);

  const [emp, setEmp] = useState("");
  const list = useQuery({
    queryKey: [PATH, "list", emp],
    queryFn: () => api<ArrearsStatement[]>(emp ? `${PATH}?employee=${emp}` : PATH),
  });
  const [viewId, setViewId] = useState<Id | null>(null);
  const detail = useQuery({
    queryKey: [PATH, "detail", viewId],
    enabled: viewId !== null,
    queryFn: () => api<ArrearsStatement>(`${PATH}/${viewId}`),
  });
  const st = viewId !== null ? detail.data ?? null : null;

  const [creating, setCreating] = useState(false);
  const [editLine, setEditLine] = useState<ArrearsLine | null>(null);
  const [confirm, setConfirm] = useState<Confirm | null>(null);

  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: emptyValues() });
  const errors = form.formState.errors;
  const lineForm = useForm<LineValues>({ resolver: zodResolver(lineSchema), defaultValues: { amount: "", included: true } });
  const req = c("required");

  // The salary revisions of the chosen employee. The earliest one is the first salary and has nothing to compare with.
  const chosen = form.watch("employee");
  const revs = useQuery({
    queryKey: ["employee-salaries", chosen],
    enabled: creating && chosen !== "",
    queryFn: () => api<EmployeeSalary[]>(`salary/employee-salaries?employee=${chosen}`),
  });
  const options = [...(revs.data ?? [])].sort((a, b) => a.effective_from.localeCompare(b.effective_from)).slice(1).reverse();
  const revisionHint =
    chosen === "" ? t("chooseEmployeeFirst") : revs.isSuccess && options.length === 0 ? t("noRevisions") : t("revisionHint");

  function refresh() {
    qc.invalidateQueries({ queryKey: [PATH] });
    qc.invalidateQueries({ queryKey: ["payroll/adjustments"] }); // posting makes an Arrears adjustment
    qc.invalidateQueries({ queryKey: ["payroll/runs"] });        // and sends that month's calculated run back to draft
  }

  const act = useMutation({
    mutationFn: ({ id, path, method, body }: { id: Id; path: string; method: "POST" | "PATCH"; body?: Record<string, unknown> }) =>
      api<ArrearsStatement>(`${PATH}/${id}/${path}`, { method, json: body ?? {} }),
    onSuccess: refresh,
  });

  function openCreate() {
    form.reset(emptyValues(emp));
    setCreating(true);
  }

  async function onCreate(v: Values) {
    try {
      const created = await save.mutateAsync({
        data: { revision: toId(v.revision), pay_month: `${v.pay_month}-01` },
      });
      toast.success(c("saved"));
      setCreating(false);
      refresh();
      setViewId(created.id);
    } catch (e) {
      handleSaveError(form, e);
    }
  }

  async function runConfirm() {
    if (!st || !confirm) return;
    try {
      if (confirm === "delete") {
        await remove.mutateAsync(st.id);
        setViewId(null);
        refresh();
      } else {
        await act.mutateAsync({ id: st.id, path: confirm === "post" ? "post" : "calculate", method: "POST" });
      }
      toast.success(t(`done.${confirm}`));
      setConfirm(null);
    } catch (e) {
      toast.error(describeError(e));
      setConfirm(null);
    }
  }

  async function toggleIncluded(line: ArrearsLine, included: boolean) {
    if (!st) return;
    try {
      await act.mutateAsync({ id: st.id, path: `lines/${line.id}`, method: "PATCH", body: { included } });
    } catch (e) {
      toast.error(describeError(e));
    }
  }

  function openLine(line: ArrearsLine) {
    lineForm.reset({ amount: line.amount, included: line.included });
    setEditLine(line);
  }

  async function onSaveLine(v: LineValues) {
    if (!st || !editLine) return;
    try {
      await act.mutateAsync({ id: st.id, path: `lines/${editLine.id}`, method: "PATCH", body: { amount: v.amount, included: v.included } });
      toast.success(t("done.line"));
      setEditLine(null);
    } catch (e) {
      handleSaveError(lineForm, e);
    }
  }

  const rows = list.data ?? [];
  const lines = st?.lines ?? [];
  const editable = !!st && st.status === "calculated" && canPrepare;

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle>{t("title")}</CardTitle>
          <div className="flex flex-wrap items-center gap-2">
            <NativeSelect aria-label={t("employee")} value={emp} onChange={(e) => setEmp(e.target.value)}>
              <option value="">{t("allEmployees")}</option>
              {employees.map((e) => (
                <option key={e.id} value={String(e.id)}>
                  {nameOf(e.id)}
                </option>
              ))}
            </NativeSelect>
            {canPrepare && (
              <Button size="sm" onClick={openCreate}>
                <Plus className="size-4" />
                {t("add")}
              </Button>
            )}
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-xs text-muted-foreground">{t("hint")}</p>
          {list.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : list.isError ? (
            <p className="text-sm text-destructive">{describeError(list.error)}</p>
          ) : rows.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("none")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("employee")}</TableHead>
                  <TableHead>{t("effectiveFrom")}</TableHead>
                  <TableHead>{t("payMonth")}</TableHead>
                  <TableHead className="text-right">{t("payable")}</TableHead>
                  <TableHead className="text-right">{t("total")}</TableHead>
                  <TableHead>{t("status")}</TableHead>
                  <TableHead className="w-16 text-right">{c("actions")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((r) => (
                  <TableRow key={r.id}>
                    <TableCell className="font-medium">
                      {r.employee_code} {r.employee_name}
                    </TableCell>
                    <TableCell>{r.effective_from}</TableCell>
                    <TableCell>{monthLabel(r.pay_month)}</TableCell>
                    <TableCell className="text-right">
                      {r.payable_count} / {r.line_count}
                    </TableCell>
                    <TableCell className="text-right">{money(r.total_amount)}</TableCell>
                    <TableCell>
                      <StatusBadge status={r.status} />
                    </TableCell>
                    <TableCell className="text-right">
                      <Button variant="ghost" size="sm" aria-label={t("view")} onClick={() => setViewId(r.id)}>
                        <Eye className="size-4" />
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Dialog open={viewId !== null} onOpenChange={(o) => !o && setViewId(null)}>
        <DialogContent className="sm:max-w-4xl">
          <DialogHeader>
            <DialogTitle>
              {t("detailTitle")}
              {st ? ` - ${st.employee_code} ${st.employee_name}` : ""}
            </DialogTitle>
          </DialogHeader>
          {detail.isPending ? (
            <Skeleton className="h-40 w-full" />
          ) : detail.isError ? (
            <p className="text-sm text-destructive">{describeError(detail.error)}</p>
          ) : st ? (
            <div className="max-h-[65vh] space-y-3 overflow-y-auto">
              <div className="flex flex-wrap items-center gap-3">
                <StatusBadge status={st.status} />
                <span className="text-sm">
                  {t("effectiveFrom")}: <span className="font-medium">{st.effective_from}</span>
                </span>
                <span className="text-sm">
                  {t("payMonth")}: <span className="font-medium">{monthLabel(st.pay_month)}</span>
                </span>
                <span className="text-sm">
                  {t("payable")}: <span className="font-medium">{st.payable_count}</span> | {t("total")}:{" "}
                  <span className="font-medium">{money(st.total_amount)}</span>
                </span>
              </div>
              {st.status === "posted" && <p className="text-sm">{t("postedHint")}</p>}
              {st.status === "draft" || lines.length === 0 ? (
                <p className="text-sm text-muted-foreground">{st.status === "draft" ? t("notCalculated") : t("noLines")}</p>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>{t("month")}</TableHead>
                      <TableHead className="text-right">{t("oldMonthly")}</TableHead>
                      <TableHead className="text-right">{t("newMonthly")}</TableHead>
                      <TableHead className="text-right">{t("paidDays")}</TableHead>
                      <TableHead className="text-right">{t("calculated")}</TableHead>
                      <TableHead className="text-right">{t("amount")}</TableHead>
                      <TableHead>{t("included")}</TableHead>
                      <TableHead>{t("reason")}</TableHead>
                      {editable && <TableHead className="w-12" />}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {lines.map((l) => (
                      <TableRow key={l.id} className={l.included ? "" : "text-muted-foreground"}>
                        <TableCell className="font-medium">{monthLabel(l.month)}</TableCell>
                        <TableCell className="text-right">{money(l.old_monthly)}</TableCell>
                        <TableCell className="text-right">{money(l.new_monthly)}</TableCell>
                        <TableCell className="text-right">
                          {l.paid_days} / {l.month_days}
                        </TableCell>
                        <TableCell className="text-right">{money(l.calculated_amount)}</TableCell>
                        <TableCell className="text-right">{money(l.amount)}</TableCell>
                        <TableCell>
                          <input
                            type="checkbox"
                            className="size-4"
                            aria-label={t("included")}
                            checked={l.included}
                            disabled={!editable || act.isPending || Number(l.calculated_amount) <= 0}
                            onChange={(e) => toggleIncluded(l, e.target.checked)}
                          />
                        </TableCell>
                        <TableCell className="max-w-56 text-xs">{l.reason || "-"}</TableCell>
                        {editable && (
                          <TableCell className="text-right">
                            <Button
                              variant="ghost"
                              size="sm"
                              aria-label={t("editLine")}
                              disabled={Number(l.calculated_amount) <= 0}
                              onClick={() => openLine(l)}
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
            </div>
          ) : null}
          {st && (
            <DialogFooter className="flex-wrap">
              {(canPrepare || canApprove) && st.status !== "draft" && (
                <StatementButtons path={`${PATH}/${st.id}`} name={`arrears-statement-${st.employee_code}`} />
              )}
              {st.status !== "posted" && canPrepare && (
                <Button variant="outline" onClick={() => setConfirm("calculate")}>
                  {st.status === "draft" ? t("actions.calculate") : t("actions.recalculate")}
                </Button>
              )}
              {st.status === "calculated" && canApprove && st.payable_count > 0 && (
                <Button onClick={() => setConfirm("post")}>{t("actions.post")}</Button>
              )}
              {st.status !== "posted" && canPrepare && (
                <Button variant="destructive" onClick={() => setConfirm("delete")}>
                  <Trash2 className="size-4" />
                  {t("actions.delete")}
                </Button>
              )}
            </DialogFooter>
          )}
        </DialogContent>
      </Dialog>

      <Dialog open={creating} onOpenChange={(o) => !o && setCreating(false)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("addTitle")}</DialogTitle>
          </DialogHeader>
          <form onSubmit={form.handleSubmit(onCreate)} className="space-y-4" noValidate>
            <FormField id="ar-employee" label={t("employee")} error={fieldError(errors.employee, req)}>
              <NativeSelect id="ar-employee" {...form.register("employee", { onChange: () => form.setValue("revision", "") })}>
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
            <FormField id="ar-revision" label={t("revision")} hint={revisionHint} error={fieldError(errors.revision, req)}>
              <NativeSelect id="ar-revision" disabled={chosen === "" || revs.isPending} {...form.register("revision")}>
                <option value="">{chosen !== "" && revs.isPending ? c("loading") : c("choose")}</option>
                {options.map((r) => (
                  <option key={r.id} value={String(r.id)}>
                    {r.effective_from} - {money(r.breakdown?.monthly_ctc)}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="ar-month" label={t("payMonth")} hint={t("payMonthHint")} error={fieldError(errors.pay_month, req)}>
              <Input id="ar-month" type="month" {...form.register("pay_month")} />
            </FormField>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setCreating(false)}>
                {c("cancel")}
              </Button>
              <Button type="submit" disabled={form.formState.isSubmitting}>
                {c("save")}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={editLine !== null} onOpenChange={(o) => !o && setEditLine(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("editLine")}</DialogTitle>
          </DialogHeader>
          {editLine && (
            <form onSubmit={lineForm.handleSubmit(onSaveLine)} className="space-y-4" noValidate>
              <p className="text-sm font-medium">{monthLabel(editLine.month)}</p>
              <FormField
                id="al-amount"
                label={t("amount")}
                hint={t("editLineHint", { max: money(editLine.calculated_amount) })}
                error={fieldError(lineForm.formState.errors.amount, req, t("invalidAmount"))}
              >
                <Input id="al-amount" inputMode="decimal" {...lineForm.register("amount")} />
              </FormField>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" className="size-4" {...lineForm.register("included")} />
                {t("included")}
              </label>
              <DialogFooter>
                <Button type="button" variant="outline" onClick={() => setEditLine(null)}>
                  {c("cancel")}
                </Button>
                <Button type="submit" disabled={lineForm.formState.isSubmitting}>
                  {c("save")}
                </Button>
              </DialogFooter>
            </form>
          )}
        </DialogContent>
      </Dialog>

      <Dialog open={confirm !== null} onOpenChange={(o) => !o && setConfirm(null)}>
        <DialogContent>
          {st && confirm && (
            <>
              <DialogHeader>
                <DialogTitle>{t(`confirm.${confirm}.title`)}</DialogTitle>
              </DialogHeader>
              <p className="text-sm">
                {confirm === "calculate" && st.status === "calculated"
                  ? t("confirm.calculate.textAgain")
                  : t(`confirm.${confirm}.text`, {
                      name: st.employee_name,
                      date: st.effective_from,
                      amount: money(st.total_amount),
                      month: monthLabel(st.pay_month),
                    })}
              </p>
              <DialogFooter>
                <Button variant="outline" onClick={() => setConfirm(null)}>
                  {t("back")}
                </Button>
                <Button
                  variant={confirm === "delete" ? "destructive" : "default"}
                  onClick={runConfirm}
                  disabled={act.isPending || remove.isPending}
                >
                  {confirm === "calculate" ? t("actions.calculate") : confirm === "post" ? t("actions.post") : t("actions.delete")}
                </Button>
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}