"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useLocale, useTranslations } from "next-intl";
import { useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { FormField } from "@/components/form-field";
import { NativeSelect } from "@/components/native-select";
import { useChoices } from "@/lib/choices";
import { useList, useRemove, useSave } from "@/lib/crud";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import { money } from "@/lib/money";
import type { LwfRule } from "@/lib/payroll-types";
import { canManage } from "@/lib/roles";
import { MONEY_RE } from "@/lib/tax";
import { useMe } from "@/lib/use-me";

const PATH = "payroll/lwf-rules";
const ALL_MONTHS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12];

const optionalMoney = z.string().trim().refine((v) => v === "" || MONEY_RE.test(v));
const schema = z
  .object({
    state: z.string().min(1),
    employee_amount: z.string().trim().regex(MONEY_RE),
    employer_amount: z.string().trim().regex(MONEY_RE),
    months: z.array(z.number()).min(1),
    wage_above: optionalMoney,
    wage_up_to: optionalMoney,
    effective_from: z.string().min(1),
    effective_to: z.string(),
    source: z.string().trim(),
  })
  .refine((v) => v.effective_to === "" || v.effective_to >= v.effective_from, { path: ["effective_to"] });
type Values = z.infer<typeof schema>;

const firstOfThisMonth = () => `${new Date().toLocaleDateString("en-CA").slice(0, 7)}-01`;
const emptyValues = (): Values => ({
  state: "",
  employee_amount: "",
  employer_amount: "",
  months: [],
  wage_above: "0",
  wage_up_to: "",
  effective_from: firstOfThisMonth(),
  effective_to: "",
  source: "",
});

export function LwfRules() {
  const t = useTranslations("lwf");
  const c = useTranslations("common");
  const locale = useLocale();
  const qc = useQueryClient();
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;
  const list = useList<LwfRule>(PATH);
  const save = useSave<LwfRule>(PATH);
  const remove = useRemove(PATH);
  const choices = useChoices(PATH, writable);
  const states = choices.data?.state ?? [];

  const [stateFilter, setStateFilter] = useState("");
  const [editing, setEditing] = useState<LwfRule | "new" | null>(null);
  const [deleting, setDeleting] = useState<LwfRule | null>(null);
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: emptyValues() });
  const errors = form.formState.errors;
  const req = c("required");
  const picked = form.watch("months");
  const editingItem = editing !== null && editing !== "new" ? editing : null;

  const monthName = (m: number) => new Date(2000, m - 1, 1).toLocaleDateString(locale, { month: "short" });
  const dateText = (d: string | null) => (d ? new Date(`${d}T00:00:00`).toLocaleDateString(locale) : "-");
  const band = (r: LwfRule) => {
    const above = Number(r.wage_above) > 0;
    if (above && r.wage_up_to) return t("bandRange", { above: money(r.wage_above), upto: money(r.wage_up_to) });
    if (above) return t("bandAbove", { above: money(r.wage_above) });
    if (r.wage_up_to) return t("bandUpTo", { upto: money(r.wage_up_to) });
    return t("bandAll");
  };

  function refreshRuns() {
    // a rule change sends calculated runs from its start month back to draft
    qc.invalidateQueries({ queryKey: ["payroll/runs"] });
  }

  function openForm(item: LwfRule | "new") {
    form.reset(
      item === "new"
        ? emptyValues()
        : {
            state: item.state,
            employee_amount: item.employee_amount,
            employer_amount: item.employer_amount,
            months: [...item.months].sort((a, b) => a - b),
            wage_above: item.wage_above,
            wage_up_to: item.wage_up_to ?? "",
            effective_from: item.effective_from,
            effective_to: item.effective_to ?? "",
            source: item.source,
          },
    );
    setEditing(item);
  }

  function toggleMonth(m: number) {
    const next = picked.includes(m) ? picked.filter((x) => x !== m) : [...picked, m].sort((a, b) => a - b);
    form.setValue("months", next, { shouldDirty: true, shouldValidate: form.formState.isSubmitted });
  }

  async function onSubmit(v: Values) {
    try {
      await save.mutateAsync({
        id: editingItem ? editingItem.id : undefined,
        data: {
          state: v.state,
          employee_amount: v.employee_amount,
          employer_amount: v.employer_amount,
          months: v.months,
          wage_above: v.wage_above || "0",
          wage_up_to: v.wage_up_to || null,
          effective_from: v.effective_from,
          effective_to: v.effective_to || null,
          source: v.source,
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

  const all = list.data ?? [];
  const usedStates = Array.from(new Set(all.map((r) => r.state))).sort();
  const rows = stateFilter ? all.filter((r) => r.state === stateFilter) : all;

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle>{t("title")}</CardTitle>
          <div className="flex flex-wrap items-center gap-2">
            {usedStates.length > 1 && (
              <NativeSelect aria-label={t("state")} value={stateFilter} onChange={(e) => setStateFilter(e.target.value)}>
                <option value="">{t("allStates")}</option>
                {usedStates.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </NativeSelect>
            )}
            {writable && (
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
                  <TableHead>{t("state")}</TableHead>
                  <TableHead>{t("wageBand")}</TableHead>
                  <TableHead className="text-right">{t("employeeShare")}</TableHead>
                  <TableHead className="text-right">{t("employerShare")}</TableHead>
                  <TableHead>{t("months")}</TableHead>
                  <TableHead>{t("effectiveFrom")}</TableHead>
                  <TableHead>{t("effectiveTo")}</TableHead>
                  {writable && <TableHead className="w-28 text-right">{c("actions")}</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((r) => (
                  <TableRow key={r.id} title={r.source || undefined}>
                    <TableCell className="font-medium">{r.state}</TableCell>
                    <TableCell>{band(r)}</TableCell>
                    <TableCell className="text-right">{money(r.employee_amount)}</TableCell>
                    <TableCell className="text-right">{money(r.employer_amount)}</TableCell>
                    <TableCell>{[...r.months].sort((a, b) => a - b).map(monthName).join(", ")}</TableCell>
                    <TableCell>{dateText(r.effective_from)}</TableCell>
                    <TableCell>{dateText(r.effective_to)}</TableCell>
                    {writable && (
                      <TableCell className="text-right">
                        <Button variant="ghost" size="sm" aria-label={c("edit")} onClick={() => openForm(r)}>
                          <Pencil className="size-4" />
                        </Button>
                        <Button variant="ghost" size="sm" aria-label={c("delete")} onClick={() => setDeleting(r)}>
                          <Trash2 className="size-4" />
                        </Button>
                      </TableCell>
                    )}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Dialog open={editing !== null} onOpenChange={(o) => !o && setEditing(null)}>
        <DialogContent className="max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{editing === "new" ? t("addTitle") : t("editTitle")}</DialogTitle>
          </DialogHeader>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4" noValidate>
            <FormField id="lw-state" label={t("state")} error={fieldError(errors.state, req)}>
              <NativeSelect id="lw-state" disabled={choices.isPending} {...form.register("state")}>
                <option value="">{choices.isPending ? c("loading") : c("choose")}</option>
                {states.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <div className="grid gap-4 sm:grid-cols-2">
              <FormField id="lw-employee" label={t("employeeShare")} error={fieldError(errors.employee_amount, req, t("invalidAmount"))}>
                <Input id="lw-employee" inputMode="decimal" {...form.register("employee_amount")} />
              </FormField>
              <FormField id="lw-employer" label={t("employerShare")} error={fieldError(errors.employer_amount, req, t("invalidAmount"))}>
                <Input id="lw-employer" inputMode="decimal" {...form.register("employer_amount")} />
              </FormField>
            </div>
            <FormField id="lw-months" label={t("months")} hint={t("monthsHint")} error={fieldError(errors.months, t("monthsRequired"), t("monthsRequired"))}>
              <div id="lw-months" className="grid grid-cols-3 gap-2 sm:grid-cols-4">
                {ALL_MONTHS.map((m) => (
                  <label key={m} className="flex items-center gap-2 text-sm">
                    <input type="checkbox" className="size-4" checked={picked.includes(m)} onChange={() => toggleMonth(m)} />
                    {monthName(m)}
                  </label>
                ))}
              </div>
            </FormField>
            <div className="grid gap-4 sm:grid-cols-2">
              <FormField id="lw-above" label={t("wageAbove")} hint={t("wageAboveHint")} error={fieldError(errors.wage_above, req, t("invalidAmount"))}>
                <Input id="lw-above" inputMode="decimal" {...form.register("wage_above")} />
              </FormField>
              <FormField id="lw-upto" label={t("wageUpTo")} hint={t("wageUpToHint")} error={fieldError(errors.wage_up_to, req, t("invalidAmount"))}>
                <Input id="lw-upto" inputMode="decimal" {...form.register("wage_up_to")} />
              </FormField>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <FormField id="lw-from" label={t("effectiveFrom")} hint={t("effectiveFromHint")} error={fieldError(errors.effective_from, req)}>
                <Input id="lw-from" type="date" {...form.register("effective_from")} />
              </FormField>
              <FormField id="lw-to" label={t("effectiveTo")} hint={t("effectiveToHint")} error={fieldError(errors.effective_to, req, t("endBeforeStart"))}>
                <Input id="lw-to" type="date" {...form.register("effective_to")} />
              </FormField>
            </div>
            <FormField id="lw-source" label={t("source")} hint={t("sourceHint")} error={fieldError(errors.source, req)}>
              <Input id="lw-source" maxLength={255} {...form.register("source")} />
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
          <p className="text-sm">{t("deleteText", { state: deleting?.state ?? "" })}</p>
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
