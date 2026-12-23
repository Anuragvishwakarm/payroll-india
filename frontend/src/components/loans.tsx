"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, Pencil, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { FormField } from "@/components/form-field";
import { LoanSchedule, LoanStatusBadge } from "@/components/loan-parts";
import { StatementButtons } from "@/components/statement-buttons";
import { NativeSelect } from "@/components/native-select";
import { api } from "@/lib/api";
import { useSave } from "@/lib/crud";
import { employeeLabel, isExited } from "@/lib/employee-label";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import { toId } from "@/lib/ids";
import type { Id } from "@/lib/models";
import { money } from "@/lib/money";
import { monthLabel } from "@/lib/month";
import type { Loan, LoanInstallment } from "@/lib/payroll-types";
import { MONEY_RE } from "@/lib/tax";
import { useEmployeeNames } from "@/lib/use-employees";
import { useMe } from "@/lib/use-me";

const PATH = "payroll/loans";
const KINDS = ["loan", "advance"];
const STATUSES = ["draft", "approved", "closed", "cancelled"];

const schema = z.object({
  employee: z.string().min(1),
  kind: z.string().min(1),
  principal: z.string().trim().regex(MONEY_RE).refine((v) => Number(v) > 0),
  installments: z.string().trim().regex(/^\d{1,3}$/).refine((v) => Number(v) >= 1 && Number(v) <= 120),
  start_month: z.string().min(1),
  purpose: z.string().trim(),
});
type Values = z.infer<typeof schema>;

const nextMonth = () => {
  const d = new Date();
  d.setDate(1);
  d.setMonth(d.getMonth() + 1);
  return d.toLocaleDateString("en-CA").slice(0, 7);
};
const emptyValues = (): Values => ({ employee: "", kind: "loan", principal: "", installments: "", start_month: nextMonth(), purpose: "" });

type Pending = { kind: "approve" | "cancel" | "close" | "skip"; loan: Loan; inst?: LoanInstallment };

export function Loans() {
  const t = useTranslations("loans");
  const c = useTranslations("common");
  const qc = useQueryClient();
  const { data: me } = useMe();
  const canPrepare = me?.role === "company_admin" || me?.role === "hr";
  const canApprove = me?.role === "company_admin" || me?.role === "finance";
  const { employees, nameOf } = useEmployeeNames();
  const save = useSave<Loan>(PATH);

  const [status, setStatus] = useState("");
  const [emp, setEmp] = useState("");
  const list = useQuery({
    queryKey: [PATH, status, emp],
    queryFn: () => {
      const q = [status && `status=${status}`, emp && `employee=${emp}`].filter(Boolean).join("&");
      return api<Loan[]>(q ? `${PATH}?${q}` : PATH);
    },
  });

  const [editing, setEditing] = useState<Loan | "new" | null>(null);
  const [viewId, setViewId] = useState<Id | null>(null);
  const [pending, setPending] = useState<Pending | null>(null);
  const [note, setNote] = useState("");
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: emptyValues() });
  const errors = form.formState.errors;
  const req = c("required");
  const editingItem = editing !== null && editing !== "new" ? editing : null;

  function refresh() {
    // a loan change sends calculated runs and settlements back to draft
    qc.invalidateQueries({ queryKey: [PATH] });
    qc.invalidateQueries({ queryKey: ["payroll/runs"] });
    qc.invalidateQueries({ queryKey: ["settlements"] });
  }

  const act = useMutation({
    mutationFn: ({ id, name, body }: { id: Id; name: string; body: Record<string, unknown> }) =>
      api<Loan>(`${PATH}/${id}/${name}`, { method: "POST", json: body }),
    onSuccess: refresh,
  });

  function openForm(item: Loan | "new") {
    form.reset(
      item === "new"
        ? { ...emptyValues(), employee: emp }
        : {
            employee: String(item.employee),
            kind: item.kind,
            principal: item.principal,
            installments: String(item.installments),
            start_month: item.start_month.slice(0, 7),
            purpose: item.purpose,
          },
    );
    setViewId(null);
    setEditing(item);
  }

  async function onSubmit(v: Values) {
    try {
      await save.mutateAsync({
        id: editingItem ? editingItem.id : undefined,
        data: {
          employee: toId(v.employee),
          kind: v.kind,
          principal: v.principal,
          installments: Number(v.installments),
          start_month: `${v.start_month}-01`,
          purpose: v.purpose,
        },
      });
      toast.success(c("saved"));
      setEditing(null);
      refresh();
    } catch (e) {
      handleSaveError(form, e);
    }
  }

  function ask(kind: Pending["kind"], loan: Loan, inst?: LoanInstallment) {
    setNote("");
    setPending({ kind, loan, inst });
  }

  const needsNote = pending !== null && (pending.kind === "close" || pending.kind === "skip");

  async function runPending() {
    if (!pending) return;
    const { kind, loan, inst } = pending;
    const body = kind === "close" ? { note } : kind === "skip" ? { installment: inst?.id, reason: note } : {};
    try {
      await act.mutateAsync({ id: loan.id, name: kind, body });
      toast.success(t(`done.${kind}`));
      setPending(null);
    } catch (e) {
      toast.error(describeError(e));
    }
  }

  const rows = list.data ?? [];
  const viewing = viewId !== null ? rows.find((l) => l.id === viewId) ?? null : null;
  const hasDeducted = (l: Loan) => l.schedule.some((i) => i.status === "deducted");
  const canCancel = (l: Loan) =>
    (l.status === "draft" && (canPrepare || canApprove)) || (l.status === "approved" && canApprove && !hasDeducted(l));

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle>{t("title")}</CardTitle>
          <div className="flex flex-wrap items-center gap-2">
            <NativeSelect aria-label={t("status")} value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">{t("allStatuses")}</option>
              {STATUSES.map((s) => (
                <option key={s} value={s}>
                  {t(`statuses.${s}`)}
                </option>
              ))}
            </NativeSelect>
            <NativeSelect aria-label={t("employee")} value={emp} onChange={(e) => setEmp(e.target.value)}>
              <option value="">{t("allEmployees")}</option>
              {employees.map((e) => (
                <option key={e.id} value={String(e.id)}>
                  {nameOf(e.id)}
                </option>
              ))}
            </NativeSelect>
            {canPrepare && (
              <Button size="sm" onClick={() => openForm("new")}>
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
                  <TableHead>{t("kind")}</TableHead>
                  <TableHead className="text-right">{t("principal")}</TableHead>
                  <TableHead className="text-right">{t("emi")}</TableHead>
                  <TableHead className="text-right">{t("installments")}</TableHead>
                  <TableHead>{t("firstMonth")}</TableHead>
                  <TableHead className="text-right">{t("outstanding")}</TableHead>
                  <TableHead>{t("status")}</TableHead>
                  <TableHead className="w-24 text-right">{c("actions")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((l) => (
                  <TableRow key={l.id}>
                    <TableCell className="font-medium">
                      {l.employee_code} {l.employee_name}
                    </TableCell>
                    <TableCell>{t(`kinds.${l.kind}`)}</TableCell>
                    <TableCell className="text-right">{money(l.principal)}</TableCell>
                    <TableCell className="text-right">{money(l.emi)}</TableCell>
                    <TableCell className="text-right">{l.installments}</TableCell>
                    <TableCell>{monthLabel(l.start_month)}</TableCell>
                    <TableCell className="text-right">{money(l.outstanding)}</TableCell>
                    <TableCell>
                      <LoanStatusBadge status={l.status} />
                    </TableCell>
                    <TableCell className="text-right">
                      <Button variant="ghost" size="sm" aria-label={t("view")} onClick={() => setViewId(l.id)}>
                        <Eye className="size-4" />
                      </Button>
                      {l.status === "draft" && canPrepare && (
                        <Button variant="ghost" size="sm" aria-label={t("edit")} onClick={() => openForm(l)}>
                          <Pencil className="size-4" />
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Dialog open={viewing !== null} onOpenChange={(o) => !o && setViewId(null)}>
        <DialogContent className="sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle>{t("detailTitle")}</DialogTitle>
          </DialogHeader>
          {viewing && (
            <div className="max-h-[70vh] space-y-4 overflow-y-auto">
              <div className="grid gap-3 sm:grid-cols-3">
                {[
                  [t("employee"), `${viewing.employee_code} ${viewing.employee_name}`],
                  [t("kind"), t(`kinds.${viewing.kind}`)],
                  [t("principal"), money(viewing.principal)],
                  [t("emi"), money(viewing.emi)],
                  [t("recovered"), money(viewing.recovered)],
                  [t("outstanding"), money(viewing.outstanding)],
                  [t("firstMonth"), monthLabel(viewing.start_month)],
                  [t("installments"), String(viewing.installments)],
                ].map(([name, value]) => (
                  <div key={name}>
                    <p className="text-xs text-muted-foreground">{name}</p>
                    <p className="text-sm font-medium">{value}</p>
                  </div>
                ))}
                <div>
                  <p className="text-xs text-muted-foreground">{t("status")}</p>
                  <LoanStatusBadge status={viewing.status} />
                </div>
              </div>
              {viewing.purpose && (
                <p className="text-sm">
                  <span className="text-xs text-muted-foreground">{t("purpose")}: </span>
                  {viewing.purpose}
                </p>
              )}
              {viewing.close_note && (
                <p className="text-sm">
                  <span className="text-xs text-muted-foreground">{t("closeNote")}: </span>
                  {viewing.close_note}
                </p>
              )}
              <h3 className="text-sm font-semibold">{t("schedule")}</h3>
              <LoanSchedule
                loan={viewing}
                onSkip={viewing.status === "approved" && canPrepare ? (inst) => ask("skip", viewing, inst) : undefined}
              />
            </div>
          )}
          {viewing && (
            <DialogFooter className="flex-wrap">
              {(viewing.status === "approved" || viewing.status === "closed") && (canPrepare || canApprove) && (
                <StatementButtons path={`${PATH}/${viewing.id}`} name={`loan-statement-${viewing.employee_code}`} />
              )}
              {viewing.status === "draft" && canPrepare && (
                <Button variant="outline" onClick={() => openForm(viewing)}>
                  {t("edit")}
                </Button>
              )}
              {viewing.status === "draft" && canApprove && <Button onClick={() => ask("approve", viewing)}>{t("actions.approve")}</Button>}
              {viewing.status === "approved" && canApprove && (
                <Button variant="outline" onClick={() => ask("close", viewing)}>
                  {t("actions.close")}
                </Button>
              )}
              {canCancel(viewing) && (
                <Button variant="destructive" onClick={() => ask("cancel", viewing)}>
                  {t("actions.cancel")}
                </Button>
              )}
            </DialogFooter>
          )}
        </DialogContent>
      </Dialog>

      <Dialog open={editing !== null} onOpenChange={(o) => !o && setEditing(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{editing === "new" ? t("addTitle") : t("editTitle")}</DialogTitle>
          </DialogHeader>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4" noValidate>
            <FormField id="ln-employee" label={t("employee")} error={fieldError(errors.employee, req)}>
              <NativeSelect id="ln-employee" {...form.register("employee")}>
                <option value="">{c("choose")}</option>
                {employees
                  .filter((e) => !isExited(e) || (editingItem !== null && String(editingItem.employee) === String(e.id)))
                  .map((e) => (
                    <option key={e.id} value={String(e.id)}>
                      {employeeLabel(e)}
                    </option>
                  ))}
              </NativeSelect>
            </FormField>
            <FormField id="ln-kind" label={t("kind")} error={fieldError(errors.kind, req)}>
              <NativeSelect id="ln-kind" {...form.register("kind")}>
                {KINDS.map((k) => (
                  <option key={k} value={k}>
                    {t(`kinds.${k}`)}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="ln-principal" label={t("principal")} error={fieldError(errors.principal, req, t("invalidAmount"))}>
              <Input id="ln-principal" inputMode="decimal" {...form.register("principal")} />
            </FormField>
            <FormField
              id="ln-installments"
              label={t("installments")}
              hint={t("installmentsHint")}
              error={fieldError(errors.installments, req, t("invalidInstallments"))}
            >
              <Input id="ln-installments" inputMode="numeric" {...form.register("installments")} />
            </FormField>
            <FormField id="ln-start" label={t("firstMonth")} hint={t("firstMonthHint")} error={fieldError(errors.start_month, req)}>
              <Input id="ln-start" type="month" {...form.register("start_month")} />
            </FormField>
            <FormField id="ln-purpose" label={t("purpose")} error={fieldError(errors.purpose, req)}>
              <Input id="ln-purpose" {...form.register("purpose")} />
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

      <Dialog open={pending !== null} onOpenChange={(o) => !o && setPending(null)}>
        <DialogContent>
          {pending && (
            <>
              <DialogHeader>
                <DialogTitle>{t(`confirm.${pending.kind}.title`)}</DialogTitle>
              </DialogHeader>
              <p className="text-sm">
                {t(`confirm.${pending.kind}.text`, {
                  name: pending.loan.employee_name,
                  amount: money(pending.inst ? pending.inst.amount : pending.loan.principal),
                  month: pending.inst ? monthLabel(pending.inst.month) : "",
                })}
              </p>
              {needsNote && (
                <FormField id="ln-note" label={t(`confirm.${pending.kind}.label`)}>
                  <Input id="ln-note" value={note} maxLength={255} onChange={(e) => setNote(e.target.value)} />
                </FormField>
              )}
              <DialogFooter>
                <Button variant="outline" onClick={() => setPending(null)}>
                  {t("back")}
                </Button>
                <Button
                  variant={pending.kind === "cancel" ? "destructive" : "default"}
                  onClick={runPending}
                  disabled={act.isPending || (needsNote && note.trim() === "")}
                >
                  {t(`actions.${pending.kind}`)}
                </Button>
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}