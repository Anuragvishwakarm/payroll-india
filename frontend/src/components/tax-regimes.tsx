"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { FormField } from "@/components/form-field";
import { NativeSelect } from "@/components/native-select";
import { api } from "@/lib/api";
import { useChoices } from "@/lib/choices";
import { useSave } from "@/lib/crud";
import { employeeLabel, isExited } from "@/lib/employee-label";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import { toId } from "@/lib/ids";
import { canManage } from "@/lib/roles";
import { currentTaxYear, type RegimeChoice } from "@/lib/tax";
import { useEmployeeNames } from "@/lib/use-employees";
import { useMe } from "@/lib/use-me";

const schema = z.object({ employee: z.string().min(1), tax_year: z.string().regex(/^\d{4}$/), regime: z.string().min(1) });
type Values = z.infer<typeof schema>;

export function TaxRegimes() {
  const ta = useTranslations("tax");
  const t = useTranslations("tax.regimes");
  const c = useTranslations("common");
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;
  const { employees, nameOf } = useEmployeeNames();
  const save = useSave<RegimeChoice>("tax/regime-choices");
  const choices = useChoices("tax/regime-choices", writable);
  const regimes = choices.data?.regime ?? [];
  const regimeLabel = (v: string) => regimes.find((r) => r.value === v)?.label ?? v;

  const [year, setYear] = useState(String(currentTaxYear()));
  const validYear = /^\d{4}$/.test(year);
  const list = useQuery({
    queryKey: ["tax/regime-choices", year],
    enabled: validYear,
    queryFn: () => api<RegimeChoice[]>(`tax/regime-choices?tax_year=${year}`),
  });

  const [open, setOpen] = useState(false);
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { employee: "", tax_year: year, regime: "" } });
  const errors = form.formState.errors;
  const req = c("required");

  async function onSubmit(v: Values) {
    try {
      await save.mutateAsync({ data: { employee: toId(v.employee), tax_year: Number(v.tax_year), regime: v.regime } });
      toast.success(c("saved"));
      setOpen(false);
    } catch (e) {
      handleSaveError(form, e);
    }
  }

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle>{t("title")}</CardTitle>
          <div className="flex items-center gap-2">
            <Input type="number" aria-label={ta("year")} className="w-24" value={year} onChange={(e) => setYear(e.target.value)} />
            {writable && (
              <Button
                size="sm"
                onClick={() => {
                  form.reset({ employee: "", tax_year: year, regime: "" });
                  setOpen(true);
                }}
              >
                <Plus className="size-4" />
                {t("set")}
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
                  <TableHead>{t("regime")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {list.data.map((r) => (
                  <TableRow key={r.id}>
                    <TableCell className="font-medium">{nameOf(r.employee)}</TableCell>
                    <TableCell>{regimeLabel(r.regime)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Dialog open={open} onOpenChange={(o) => !o && setOpen(false)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("set")}</DialogTitle>
          </DialogHeader>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4" noValidate>
            <FormField id="rg-employee" label={ta("employee")} error={fieldError(errors.employee, req)}>
              <NativeSelect id="rg-employee" {...form.register("employee")}>
                <option value="">{c("choose")}</option>
                {employees.filter((e) => !isExited(e)).map((e) => (
                  <option key={e.id} value={String(e.id)}>
                    {employeeLabel(e)}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="rg-year" label={ta("year")} error={fieldError(errors.tax_year, req, t("invalidYear"))}>
              <Input id="rg-year" inputMode="numeric" {...form.register("tax_year")} />
            </FormField>
            <FormField id="rg-regime" label={t("regime")} hint={t("lockHint")} error={fieldError(errors.regime, req)}>
              <NativeSelect id="rg-regime" disabled={choices.isPending} {...form.register("regime")}>
                <option value="">{choices.isPending ? c("loading") : c("choose")}</option>
                {regimes.map((r) => (
                  <option key={r.value} value={r.value}>
                    {r.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setOpen(false)}>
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