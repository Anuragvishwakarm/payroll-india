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
import { useChoices } from "@/lib/choices";
import { useSave } from "@/lib/crud";
import { employeeLabel, isExited } from "@/lib/employee-label";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import { toId } from "@/lib/ids";
import { money } from "@/lib/money";
import { monthLabel } from "@/lib/month";
import { canManage } from "@/lib/roles";
import { MONEY_RE, type Adjustment } from "@/lib/tax";
import { useEmployeeNames } from "@/lib/use-employees";
import { useMe } from "@/lib/use-me";

const schema = z.object({
  employee: z.string().min(1),
  month: z.string().min(1),
  kind: z.string().min(1),
  amount: z.string().trim().regex(MONEY_RE),
  description: z.string().trim(),
});
type Values = z.infer<typeof schema>;
const thisMonth = () => new Date().toLocaleDateString("en-CA").slice(0, 7);

export function TaxAdjustments() {
  const ta = useTranslations("tax");
  const t = useTranslations("tax.adjustments");
  const c = useTranslations("common");
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;
  const { employees, nameOf } = useEmployeeNames();
  const save = useSave<Adjustment>("tax/adjustments");
  const choices = useChoices("tax/adjustments", writable);
  const kinds = choices.data?.kind ?? [];
  const kindLabel = (v: string) => kinds.find((k) => k.value === v)?.label ?? v;

  const [month, setMonth] = useState("");
  const [emp, setEmp] = useState("");
  const list = useQuery({
    queryKey: ["tax/adjustments", month, emp],
    queryFn: () => {
      const q = [month && `month=${month}-01`, emp && `employee=${emp}`].filter(Boolean).join("&");
      return api<Adjustment[]>(q ? `tax/adjustments?${q}` : "tax/adjustments");
    },
  });

  const [editing, setEditing] = useState<Adjustment | "new" | null>(null);
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { employee: "", month: thisMonth(), kind: "", amount: "", description: "" } });
  const errors = form.formState.errors;
  const req = c("required");

  function openForm(item: Adjustment | "new") {
    form.reset(
      item === "new"
        ? { employee: "", month: thisMonth(), kind: "", amount: "", description: "" }
        : { employee: String(item.employee), month: item.month.slice(0, 7), kind: item.kind, amount: item.amount, description: item.description },
    );
    setEditing(item);
  }

  async function onSubmit(v: Values) {
    try {
      await save.mutateAsync({
        id: editing !== null && editing !== "new" ? editing.id : undefined,
        data: { employee: toId(v.employee), month: `${v.month}-01`, kind: v.kind, amount: v.amount, description: v.description },
      });
      toast.success(c("saved"));
      setEditing(null);
    } catch (e) {
      handleSaveError(form, e);
    }
  }

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle>{t("title")}</CardTitle>
          <div className="flex flex-wrap items-center gap-2">
            <Input type="month" aria-label={t("month")} className="w-40" value={month} onChange={(e) => setMonth(e.target.value)} />
            <NativeSelect aria-label={ta("employee")} value={emp} onChange={(e) => setEmp(e.target.value)}>
              <option value="">{ta("allEmployees")}</option>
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
          {list.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : list.isError ? (
            <p className="text-sm text-destructive">{describeError(list.error)}</p>
          ) : list.data.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("none")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("month")}</TableHead>
                  <TableHead>{ta("employee")}</TableHead>
                  <TableHead>{t("kind")}</TableHead>
                  <TableHead className="text-right">{t("amount")}</TableHead>
                  <TableHead>{t("description")}</TableHead>
                  {writable && <TableHead className="w-16 text-right">{c("actions")}</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {list.data.map((a) => (
                  <TableRow key={a.id}>
                    <TableCell>{monthLabel(a.month)}</TableCell>
                    <TableCell className="font-medium">{nameOf(a.employee)}</TableCell>
                    <TableCell>{kindLabel(a.kind)}</TableCell>
                    <TableCell className="text-right">{money(a.amount)}</TableCell>
                    <TableCell className="max-w-48 truncate">{a.description || "-"}</TableCell>
                    {writable && (
                      <TableCell className="text-right">
                        <Button variant="ghost" size="sm" aria-label={c("edit")} onClick={() => openForm(a)}>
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
            <DialogTitle>{editing === "new" ? t("addTitle") : t("editTitle")}</DialogTitle>
          </DialogHeader>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4" noValidate>
            <FormField id="ad-employee" label={ta("employee")} error={fieldError(errors.employee, req)}>
              <NativeSelect id="ad-employee" disabled={editing !== "new"} {...form.register("employee")}>
                <option value="">{c("choose")}</option>
                {employees
                  .filter((e) => !isExited(e) || (editing !== null && editing !== "new" && String(editing.employee) === String(e.id)))
                  .map((e) => (
                    <option key={e.id} value={String(e.id)}>
                      {employeeLabel(e)}
                    </option>
                  ))}
              </NativeSelect>
            </FormField>
            <FormField id="ad-month" label={t("month")} hint={t("monthHint")} error={fieldError(errors.month, req)}>
              <Input id="ad-month" type="month" {...form.register("month")} />
            </FormField>
            <FormField id="ad-kind" label={t("kind")} error={fieldError(errors.kind, req)}>
              <NativeSelect id="ad-kind" disabled={choices.isPending} {...form.register("kind")}>
                <option value="">{choices.isPending ? c("loading") : c("choose")}</option>
                {kinds.map((k) => (
                  <option key={k.value} value={k.value}>
                    {k.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="ad-amount" label={t("amount")} error={fieldError(errors.amount, req, t("invalidAmount"))}>
              <Input id="ad-amount" inputMode="decimal" {...form.register("amount")} />
            </FormField>
            <FormField id="ad-desc" label={t("description")} error={fieldError(errors.description, req)}>
              <Input id="ad-desc" {...form.register("description")} />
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