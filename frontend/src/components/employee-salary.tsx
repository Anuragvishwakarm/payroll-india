"use client";

import { useState } from "react";
import Link from "next/link";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, Plus } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { FormField } from "@/components/form-field";
import { NativeSelect } from "@/components/native-select";
import { api } from "@/lib/api";
import { useList } from "@/lib/crud";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import { toId } from "@/lib/ids";
import { money } from "@/lib/money";
import { canManage } from "@/lib/roles";
import type { EmployeeSalary, SalaryComponent, SalaryStructure } from "@/lib/salary-types";
import { useMe } from "@/lib/use-me";

const schema = z.object({
  structure: z.string().min(1),
  annual_ctc: z.string().trim().regex(/^\d+(\.\d{1,2})?$/),
  effective_from: z.string().min(1),
});
type Values = z.infer<typeof schema>;

// Field names of the employee record are read defensively; only strings are used.
function employeeLabel(rec: unknown): string {
  const r = (rec ?? {}) as Record<string, unknown>;
  const pick = (k: string) => (typeof r[k] === "string" ? (r[k] as string) : "");
  const full = pick("full_name") || pick("name") || [pick("first_name"), pick("last_name")].filter(Boolean).join(" ");
  const code = pick("employee_code") || pick("code");
  return [full, code && `(${code})`].filter(Boolean).join(" ") || String(r.id ?? "");
}

const today = () => new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD, local time

export function EmployeeSalaryPage({ id }: { id: string }) {
  const t = useTranslations("salary.assign");
  const c = useTranslations("common");
  const qc = useQueryClient();
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;

  const employee = useQuery({
    queryKey: ["employee", id],
    queryFn: () => api<Record<string, unknown>>(`employees/${id}`),
  });
  const key = ["employee-salaries", id];
  const history = useQuery({
    queryKey: key,
    queryFn: () => api<EmployeeSalary[]>(`salary/employee-salaries?employee=${id}`),
  });
  const structures = useList<SalaryStructure>("salary/structures");
  const components = useList<SalaryComponent>("salary/components");

  const [assigning, setAssigning] = useState(false);
  const [viewing, setViewing] = useState<EmployeeSalary | null>(null);
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { structure: "", annual_ctc: "", effective_from: today() },
  });
  const errors = form.formState.errors;
  const req = c("required");

  const create = useMutation({
    mutationFn: (data: Record<string, unknown>) =>
      api<EmployeeSalary>("salary/employee-salaries", { method: "POST", json: data }),
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
  });

  if (history.isPending || structures.isPending || components.isPending) {
    return <Skeleton className="h-64 w-full" />;
  }
  if (history.isError || structures.isError || components.isError) {
    return (
      <p className="text-sm text-destructive">
        {describeError(history.error ?? structures.error ?? components.error)}
      </p>
    );
  }

  const allStructures = structures.data;
  const structureName = (sid: unknown) =>
    allStructures.find((s) => String(s.id) === String(sid))?.name ?? String(sid);
  const componentName = (code: string) => components.data.find((x) => x.code === code)?.name ?? code;
  const activeStructures = allStructures.filter((s) => s.is_active);

  const rows = [...history.data].sort(
    (a, b) => b.effective_from.localeCompare(a.effective_from) || Number(b.id) - Number(a.id),
  );
  const currentId = rows.find((r) => r.effective_from <= today())?.id;

  function openAssign() {
    form.reset({ structure: "", annual_ctc: "", effective_from: today() });
    setAssigning(true);
  }

  async function onSubmit(values: Values) {
    try {
      await create.mutateAsync({
        employee: toId(id),
        structure: toId(values.structure),
        annual_ctc: values.annual_ctc,
        effective_from: values.effective_from,
      });
      toast.success(c("saved"));
      setAssigning(false);
    } catch (e) {
      handleSaveError(form, e);
    }
  }

  const b = viewing?.breakdown ?? null;

  return (
    <div className="space-y-4">
      <div>
        <Link href={`/employees/${id}`} className="text-sm text-muted-foreground hover:underline">
          {t("back")}
        </Link>
        <h1 className="mt-1 text-xl font-semibold">
          {t("title")}
          {employee.data ? `: ${employeeLabel(employee.data)}` : ""}
        </h1>
      </div>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>{t("history")}</CardTitle>
          {writable && (
            <Button size="sm" onClick={openAssign}>
              <Plus className="size-4" />
              {t("assign")}
            </Button>
          )}
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-xs text-muted-foreground">{t("appendOnly")}</p>
          {rows.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("none")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("effectiveFrom")}</TableHead>
                  <TableHead>{t("structure")}</TableHead>
                  <TableHead className="text-right">{t("annualCtc")}</TableHead>
                  <TableHead className="text-right">{t("monthlyCtc")}</TableHead>
                  <TableHead>{c("actions")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((r) => (
                  <TableRow key={r.id}>
                    <TableCell>
                      {r.effective_from}{" "}
                      {r.id === currentId && <Badge variant="secondary">{t("current")}</Badge>}
                    </TableCell>
                    <TableCell>{structureName(r.structure)}</TableCell>
                    <TableCell className="text-right">{money(r.annual_ctc)}</TableCell>
                    <TableCell className="text-right">{money(r.breakdown?.monthly_ctc)}</TableCell>
                    <TableCell>
                      <Button variant="ghost" size="sm" onClick={() => setViewing(r)}>
                        <Eye className="size-4" />
                        {t("view")}
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Dialog open={assigning} onOpenChange={(open) => !open && setAssigning(false)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("assignTitle")}</DialogTitle>
          </DialogHeader>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4" noValidate>
            <FormField
              id="es-structure"
              label={t("structure")}
              hint={activeStructures.length === 0 ? t("noStructures") : undefined}
              error={fieldError(errors.structure, req)}
            >
              <NativeSelect id="es-structure" {...form.register("structure")}>
                <option value="">{c("choose")}</option>
                {activeStructures.map((s) => (
                  <option key={s.id} value={String(s.id)}>
                    {s.name}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField
              id="es-ctc"
              label={t("annualCtc")}
              hint={t("ctcHint")}
              error={fieldError(errors.annual_ctc, req, t("invalidAmount"))}
            >
              <Input id="es-ctc" inputMode="decimal" {...form.register("annual_ctc")} />
            </FormField>
            <FormField
              id="es-date"
              label={t("effectiveFrom")}
              error={fieldError(errors.effective_from, req)}
            >
              <Input id="es-date" type="date" {...form.register("effective_from")} />
            </FormField>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setAssigning(false)}>
                {c("cancel")}
              </Button>
              <Button type="submit" disabled={form.formState.isSubmitting}>
                {c("save")}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={viewing !== null} onOpenChange={(open) => !open && setViewing(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("breakdownTitle")}</DialogTitle>
          </DialogHeader>
          {!b || !b.components ? (
            <p className="text-sm text-muted-foreground">{t("noBreakdown")}</p>
          ) : (
            <div className="space-y-3">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>{t("component")}</TableHead>
                    <TableHead className="text-right">{t("monthlyAmount")}</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {Object.entries(b.components).map(([code, amount]) => (
                    <TableRow key={code}>
                      <TableCell>
                        {componentName(code)} <span className="text-muted-foreground">({code})</span>
                      </TableCell>
                      <TableCell className="text-right">{money(amount)}</TableCell>
                    </TableRow>
                  ))}
                  <TableRow>
                    <TableCell className="font-medium">{t("monthlyCtc")}</TableCell>
                    <TableCell className="text-right font-medium">{money(b.monthly_ctc)}</TableCell>
                  </TableRow>
                </TableBody>
              </Table>
              <dl className="grid grid-cols-2 gap-1 text-sm">
                <dt className="text-muted-foreground">{t("wages")}</dt>
                <dd className="text-right">{money(b.wages)}</dd>
                <dt className="text-muted-foreground">{t("excluded")}</dt>
                <dd className="text-right">{money(b.excluded_components)}</dd>
                <dt className="text-muted-foreground">{t("statutory")}</dt>
                <dd className="text-right">{money(b.statutory_wages)}</dd>
              </dl>
              <Badge variant={b.wage_rule_ok ? "secondary" : "destructive"}>
                {b.wage_rule_ok ? t("ruleOk") : t("ruleFail")}
              </Badge>
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setViewing(null)}>
              {c("cancel")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}