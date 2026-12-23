"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useQuery } from "@tanstack/react-query";
import { Pencil, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { FormField } from "@/components/form-field";
import { NativeSelect } from "@/components/native-select";
import { api } from "@/lib/api";
import { useSave } from "@/lib/crud";
import { employeeLabel, isExited } from "@/lib/employee-label";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import { toId } from "@/lib/ids";
import { money } from "@/lib/money";
import { canManage } from "@/lib/roles";
import { currentTaxYear, MONEY_RE, type Opening } from "@/lib/tax";
import { useEmployeeNames } from "@/lib/use-employees";
import { useMe } from "@/lib/use-me";

const amt = z.string().trim().regex(MONEY_RE);
const schema = z.object({
  employee: z.string(),
  taxable_income: amt,
  tds_deducted: amt,
  pf_paid: amt,
  pt_paid: amt,
  covers_through: z.string(),
  note: z.string().trim(),
});
type Values = z.infer<typeof schema>;
const EMPTY: Values = { employee: "", taxable_income: "0", tds_deducted: "0", pf_paid: "0", pt_paid: "0", covers_through: "", note: "" };

export function TaxOpenings() {
  const ta = useTranslations("tax");
  const t = useTranslations("tax.openings");
  const c = useTranslations("common");
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;
  const { employees, nameOf } = useEmployeeNames();
  const save = useSave<Opening>("tax/openings");

  const [year, setYear] = useState(String(currentTaxYear()));
  const validYear = /^\d{4}$/.test(year);
  const list = useQuery({
    queryKey: ["tax/openings", year],
    enabled: validYear,
    queryFn: () => api<Opening[]>(`tax/openings?tax_year=${year}`),
  });

  const [editing, setEditing] = useState<Opening | "new" | null>(null);
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: EMPTY });
  const errors = form.formState.errors;
  const req = c("required");
  const bad = t("invalidAmount");
  const taken = new Set((list.data ?? []).map((o) => String(o.employee)));

  function openForm(item: Opening | "new") {
    form.reset(
      item === "new"
        ? EMPTY
        : {
            employee: String(item.employee),
            taxable_income: item.taxable_income,
            tds_deducted: item.tds_deducted,
            pf_paid: item.pf_paid,
            pt_paid: item.pt_paid,
            covers_through: item.covers_through?.slice(0, 7) ?? "",
            note: item.note,
          },
    );
    setEditing(item);
  }

  async function onSubmit(v: Values) {
    const isNew = editing === "new";
    if (isNew && !v.employee) return form.setError("employee", { message: req });
    const data: Record<string, unknown> = {
      taxable_income: v.taxable_income,
      tds_deducted: v.tds_deducted,
      pf_paid: v.pf_paid,
      pt_paid: v.pt_paid,
      covers_through: v.covers_through ? `${v.covers_through}-01` : null,
      note: v.note,
    };
    if (isNew) Object.assign(data, { employee: toId(v.employee), tax_year: Number(year) });
    try {
      await save.mutateAsync({ id: editing !== null && editing !== "new" ? editing.id : undefined, data });
      toast.success(c("saved"));
      setEditing(null);
    } catch (e) {
      handleSaveError(form, e);
    }
  }

  const field = (name: "taxable_income" | "tds_deducted" | "pf_paid" | "pt_paid", label: string) => (
    <FormField id={`to-${name}`} label={label} error={fieldError(errors[name], req, bad)}>
      <Input id={`to-${name}`} inputMode="decimal" {...form.register(name)} />
    </FormField>
  );

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle>{t("title")}</CardTitle>
          <div className="flex items-center gap-2">
            <Input type="number" aria-label={ta("year")} className="w-24" value={year} onChange={(e) => setYear(e.target.value)} />
            {writable && validYear && (
              <Button size="sm" onClick={() => openForm("new")}>
                <Plus className="size-4" />
                {c("add")}
              </Button>
            )}
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-xs text-muted-foreground">{t("hint")}</p>
          {!validYear ? (
            <p className="text-sm text-muted-foreground">{ta("pickYear")}</p>
          ) : list.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : list.isError ? (
            <p className="text-sm text-destructive">{describeError(list.error)}</p>
          ) : list.data.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("none")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{ta("employee")}</TableHead>
                  <TableHead className="text-right">{t("taxableIncome")}</TableHead>
                  <TableHead className="text-right">{t("tdsDeducted")}</TableHead>
                  <TableHead className="text-right">{t("pfPaid")}</TableHead>
                  <TableHead className="text-right">{t("ptPaid")}</TableHead>
                  <TableHead>{t("coversThrough")}</TableHead>
                  {writable && <TableHead className="w-16 text-right">{c("actions")}</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {list.data.map((o) => (
                  <TableRow key={o.id}>
                    <TableCell className="font-medium">{nameOf(o.employee)}</TableCell>
                    <TableCell className="text-right">{money(o.taxable_income)}</TableCell>
                    <TableCell className="text-right">{money(o.tds_deducted)}</TableCell>
                    <TableCell className="text-right">{money(o.pf_paid)}</TableCell>
                    <TableCell className="text-right">{money(o.pt_paid)}</TableCell>
                    <TableCell>{o.covers_through?.slice(0, 7) ?? "-"}</TableCell>
                    {writable && (
                      <TableCell className="text-right">
                        <Button variant="ghost" size="sm" aria-label={c("edit")} onClick={() => openForm(o)}>
                          <Pencil className="size-4" />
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
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{editing === "new" ? t("addTitle", { year }) : t("editTitle", { year })}</DialogTitle>
          </DialogHeader>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4" noValidate>
            {editing === "new" ? (
              <FormField id="to-employee" label={ta("employee")} error={fieldError(errors.employee, req)}>
                <NativeSelect id="to-employee" {...form.register("employee")}>
                  <option value="">{c("choose")}</option>
                  {employees
                    .filter((e) => !isExited(e) && !taken.has(String(e.id)))
                    .map((e) => (
                      <option key={e.id} value={String(e.id)}>
                        {employeeLabel(e)}
                      </option>
                    ))}
                </NativeSelect>
              </FormField>
            ) : (
              editing !== null && <p className="text-sm font-medium">{nameOf(editing.employee)}</p>
            )}
            {field("taxable_income", t("taxableIncome"))}
            {field("tds_deducted", t("tdsDeducted"))}
            {field("pf_paid", t("pfPaid"))}
            {field("pt_paid", t("ptPaid"))}
            <FormField id="to-covers" label={t("coversThrough")} hint={t("coversHint")} error={fieldError(errors.covers_through, req)}>
              <Input id="to-covers" type="month" {...form.register("covers_through")} />
            </FormField>
            <FormField id="to-note" label={t("note")} error={fieldError(errors.note, req)}>
              <Input id="to-note" {...form.register("note")} />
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
    </>
  );
}