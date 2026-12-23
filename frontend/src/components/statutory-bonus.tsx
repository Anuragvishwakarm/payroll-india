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
import { api } from "@/lib/api";
import { useRemove, useSave } from "@/lib/crud";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import type { Id } from "@/lib/models";
import { money } from "@/lib/money";
import { monthLabel } from "@/lib/month";
import type { BonusLine, BonusRun } from "@/lib/payroll-types";
import { MONEY_RE } from "@/lib/tax";
import { useMe } from "@/lib/use-me";

const PATH = "payroll/bonus";

const positive = (v: string) => Number(v) > 0;
const schema = z.object({
  fy_start: z.string().trim().regex(/^\d{4}$/),
  pay_month: z.string().min(1),
  rate: z.string().trim().regex(/^\d{1,2}(\.\d{1,2})?$/).refine((v) => Number(v) >= 8.33 && Number(v) <= 20),
  wage_ceiling: z.string().trim().regex(MONEY_RE).refine(positive),
  eligibility_limit: z.string().trim().regex(MONEY_RE).refine(positive),
  min_days: z.string().trim().regex(/^\d{1,3}$/).refine((v) => Number(v) >= 1 && Number(v) <= 366),
});
type Values = z.infer<typeof schema>;

const fyNow = () => {
  const d = new Date();
  return d.getMonth() >= 3 ? d.getFullYear() : d.getFullYear() - 1;
};
const emptyValues = (): Values => {
  const fy = fyNow();
  return { fy_start: String(fy), pay_month: `${fy + 1}-03`, rate: "8.33", wage_ceiling: "7000", eligibility_limit: "21000", min_days: "30" };
};

const lineSchema = z.object({ amount: z.string().trim().regex(MONEY_RE), included: z.boolean() });
type LineValues = z.infer<typeof lineSchema>;

type Confirm = "calculate" | "post" | "delete";

function StatusBadge({ status }: { status: string }) {
  const t = useTranslations("bonus");
  return <Badge variant={status === "posted" ? "secondary" : "outline"}>{t(`statuses.${status}`)}</Badge>;
}

export function StatutoryBonus() {
  const t = useTranslations("bonus");
  const c = useTranslations("common");
  const qc = useQueryClient();
  const { data: me } = useMe();
  const canPrepare = me?.role === "company_admin" || me?.role === "hr";
  const canApprove = me?.role === "company_admin" || me?.role === "finance";
  const save = useSave<BonusRun>(PATH);
  const remove = useRemove(PATH);

  const list = useQuery({ queryKey: [PATH, "list"], queryFn: () => api<BonusRun[]>(PATH) });
  const [viewId, setViewId] = useState<Id | null>(null);
  const detail = useQuery({
    queryKey: [PATH, "detail", viewId],
    enabled: viewId !== null,
    queryFn: () => api<BonusRun>(`${PATH}/${viewId}`),
  });
  const run = viewId !== null ? detail.data ?? null : null;

  const [creating, setCreating] = useState(false);
  const [editLine, setEditLine] = useState<BonusLine | null>(null);
  const [confirm, setConfirm] = useState<Confirm | null>(null);

  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: emptyValues() });
  const errors = form.formState.errors;
  const lineForm = useForm<LineValues>({ resolver: zodResolver(lineSchema), defaultValues: { amount: "", included: true } });
  const req = c("required");

  function refresh() {
    qc.invalidateQueries({ queryKey: [PATH] });
    qc.invalidateQueries({ queryKey: ["payroll/adjustments"] });   // posting makes Bonus adjustments
    qc.invalidateQueries({ queryKey: ["payroll/runs"] });          // and sends that month's calculated run back to draft
  }

  const act = useMutation({
    mutationFn: ({ id, path, method, body }: { id: Id; path: string; method: "POST" | "PATCH"; body?: Record<string, unknown> }) =>
      api<BonusRun>(`${PATH}/${id}/${path}`, { method, json: body ?? {} }),
    onSuccess: refresh,
  });

  function openCreate() {
    form.reset(emptyValues());
    setCreating(true);
  }

  async function onCreate(v: Values) {
    try {
      await save.mutateAsync({
        data: {
          fy_start: Number(v.fy_start),
          pay_month: `${v.pay_month}-01`,
          rate: v.rate,
          wage_ceiling: v.wage_ceiling,
          eligibility_limit: v.eligibility_limit,
          min_days: Number(v.min_days),
        },
      });
      toast.success(c("saved"));
      setCreating(false);
      refresh();
    } catch (e) {
      handleSaveError(form, e);
    }
  }

  async function runConfirm() {
    if (!run || !confirm) return;
    try {
      if (confirm === "delete") {
        await remove.mutateAsync(run.id);
        setViewId(null);
        refresh();
      } else {
        await act.mutateAsync({ id: run.id, path: confirm === "post" ? "post" : "calculate", method: "POST" });
      }
      toast.success(t(`done.${confirm}`));
      setConfirm(null);
    } catch (e) {
      toast.error(describeError(e));
      setConfirm(null);
    }
  }

  async function toggleIncluded(line: BonusLine, included: boolean) {
    if (!run) return;
    try {
      await act.mutateAsync({ id: run.id, path: `lines/${line.id}`, method: "PATCH", body: { included } });
    } catch (e) {
      toast.error(describeError(e));
    }
  }

  function openLine(line: BonusLine) {
    lineForm.reset({ amount: line.amount, included: line.included });
    setEditLine(line);
  }

  async function onSaveLine(v: LineValues) {
    if (!run || !editLine) return;
    try {
      await act.mutateAsync({ id: run.id, path: `lines/${editLine.id}`, method: "PATCH", body: { amount: v.amount, included: v.included } });
      toast.success(t("done.line"));
      setEditLine(null);
    } catch (e) {
      handleSaveError(lineForm, e);
    }
  }

  const rows = list.data ?? [];
  const lines = run?.lines ?? [];
  const editable = !!run && run.status === "calculated" && canPrepare;
  const maxFor = (l: BonusLine) => ((Number(l.wage_base) * 20) / 100).toFixed(2);

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle>{t("title")}</CardTitle>
          {canPrepare && (
            <Button size="sm" onClick={openCreate}>
              <Plus className="size-4" />
              {t("add")}
            </Button>
          )}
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
                  <TableHead>{t("financialYear")}</TableHead>
                  <TableHead>{t("payMonth")}</TableHead>
                  <TableHead className="text-right">{t("rate")}</TableHead>
                  <TableHead className="text-right">{t("payable")}</TableHead>
                  <TableHead className="text-right">{t("total")}</TableHead>
                  <TableHead>{t("status")}</TableHead>
                  <TableHead className="w-16 text-right">{c("actions")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((r) => (
                  <TableRow key={r.id}>
                    <TableCell className="font-medium">{r.fy_label}</TableCell>
                    <TableCell>{monthLabel(r.pay_month)}</TableCell>
                    <TableCell className="text-right">{r.rate}%</TableCell>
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
              {run ? ` - ${run.fy_label}` : ""}
            </DialogTitle>
          </DialogHeader>
          {detail.isPending ? (
            <Skeleton className="h-40 w-full" />
          ) : detail.isError ? (
            <p className="text-sm text-destructive">{describeError(detail.error)}</p>
          ) : run ? (
            <div className="max-h-[65vh] space-y-3 overflow-y-auto">
              <div className="flex flex-wrap items-center gap-3">
                <StatusBadge status={run.status} />
                <span className="text-sm">
                  {t("payMonth")}: <span className="font-medium">{monthLabel(run.pay_month)}</span>
                </span>
                <span className="text-sm">
                  {t("payable")}: <span className="font-medium">{run.payable_count}</span> | {t("total")}:{" "}
                  <span className="font-medium">{money(run.total_amount)}</span>
                </span>
              </div>
              <p className="text-xs text-muted-foreground">
                {t("rules", { rate: run.rate, ceiling: money(run.wage_ceiling), limit: money(run.eligibility_limit), days: run.min_days })}
              </p>
              {run.status === "posted" && <p className="text-sm">{t("postedHint")}</p>}
              {run.status === "draft" || lines.length === 0 ? (
                <p className="text-sm text-muted-foreground">{run.status === "draft" ? t("notCalculated") : t("noLines")}</p>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>{t("employee")}</TableHead>
                      <TableHead className="text-right">{t("monthsCounted")}</TableHead>
                      <TableHead className="text-right">{t("paidDays")}</TableHead>
                      <TableHead className="text-right">{t("wageBase")}</TableHead>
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
                        <TableCell className="font-medium">
                          {l.employee_code} {l.employee_name}
                        </TableCell>
                        <TableCell className="text-right">{l.months_counted}</TableCell>
                        <TableCell className="text-right">{l.paid_days}</TableCell>
                        <TableCell className="text-right">{money(l.wage_base)}</TableCell>
                        <TableCell className="text-right">{money(l.calculated_amount)}</TableCell>
                        <TableCell className="text-right">{money(l.amount)}</TableCell>
                        <TableCell>
                          <input
                            type="checkbox"
                            className="size-4"
                            aria-label={t("included")}
                            checked={l.included}
                            disabled={!editable || act.isPending}
                            onChange={(e) => toggleIncluded(l, e.target.checked)}
                          />
                        </TableCell>
                        <TableCell className="max-w-56 text-xs">{l.reason || "-"}</TableCell>
                        {editable && (
                          <TableCell className="text-right">
                            <Button variant="ghost" size="sm" aria-label={t("editLine")} onClick={() => openLine(l)}>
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
          {run && (
            <DialogFooter className="flex-wrap">
              {(canPrepare || canApprove) && run.status !== "draft" && (
                <StatementButtons path={`${PATH}/${run.id}`} name={`bonus-statement-${run.fy_label}`} />
              )}
              {run.status !== "posted" && canPrepare && (
                <Button variant="outline" onClick={() => setConfirm("calculate")}>
                  {run.status === "draft" ? t("actions.calculate") : t("actions.recalculate")}
                </Button>
              )}
              {run.status === "calculated" && canApprove && run.payable_count > 0 && (
                <Button onClick={() => setConfirm("post")}>{t("actions.post")}</Button>
              )}
              {run.status !== "posted" && canPrepare && (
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
            <FormField id="bn-fy" label={t("fy")} hint={t("fyHint")} error={fieldError(errors.fy_start, req, t("invalidYear"))}>
              <Input id="bn-fy" inputMode="numeric" {...form.register("fy_start")} />
            </FormField>
            <FormField id="bn-month" label={t("payMonth")} hint={t("payMonthHint")} error={fieldError(errors.pay_month, req)}>
              <Input id="bn-month" type="month" {...form.register("pay_month")} />
            </FormField>
            <FormField id="bn-rate" label={t("rate")} hint={t("rateHint")} error={fieldError(errors.rate, req, t("invalidRate"))}>
              <Input id="bn-rate" inputMode="decimal" {...form.register("rate")} />
            </FormField>
            <FormField id="bn-ceiling" label={t("ceiling")} hint={t("ceilingHint")} error={fieldError(errors.wage_ceiling, req, t("invalidAmount"))}>
              <Input id="bn-ceiling" inputMode="decimal" {...form.register("wage_ceiling")} />
            </FormField>
            <FormField id="bn-limit" label={t("limit")} hint={t("limitHint")} error={fieldError(errors.eligibility_limit, req, t("invalidAmount"))}>
              <Input id="bn-limit" inputMode="decimal" {...form.register("eligibility_limit")} />
            </FormField>
            <FormField id="bn-days" label={t("minDays")} hint={t("minDaysHint")} error={fieldError(errors.min_days, req, t("invalidDays"))}>
              <Input id="bn-days" inputMode="numeric" {...form.register("min_days")} />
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
              <p className="text-sm font-medium">
                {editLine.employee_code} {editLine.employee_name}
              </p>
              <FormField
                id="bl-amount"
                label={t("amount")}
                hint={t("editLineHint", { max: money(maxFor(editLine)) })}
                error={fieldError(lineForm.formState.errors.amount, req, t("invalidAmount"))}
              >
                <Input id="bl-amount" inputMode="decimal" {...lineForm.register("amount")} />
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
          {run && confirm && (
            <>
              <DialogHeader>
                <DialogTitle>{t(`confirm.${confirm}.title`)}</DialogTitle>
              </DialogHeader>
              <p className="text-sm">
                {confirm === "calculate" && run.status === "calculated"
                  ? t("confirm.calculate.textAgain")
                  : t(`confirm.${confirm}.text`, {
                      year: run.fy_label,
                      count: run.payable_count,
                      amount: money(run.total_amount),
                      month: monthLabel(run.pay_month),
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