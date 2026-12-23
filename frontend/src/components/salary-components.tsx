"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { Pencil, Plus } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { FormField } from "@/components/form-field";
import { NativeSelect } from "@/components/native-select";
import { useChoices } from "@/lib/choices";
import { useList, useSave } from "@/lib/crud";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import { canManage } from "@/lib/roles";
import type { SalaryComponent } from "@/lib/salary-types";
import { useMe } from "@/lib/use-me";

const schema = z.object({
  code: z.string().trim().min(1),
  name: z.string().trim().min(1),
  category: z.string().min(1),
  is_taxable: z.boolean(),
  is_active: z.boolean(),
});
type Values = z.infer<typeof schema>;

const EMPTY: Values = { code: "", name: "", category: "", is_taxable: true, is_active: true };

export function SalaryComponents() {
  const t = useTranslations("salary.components");
  const c = useTranslations("common");
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;

  const list = useList<SalaryComponent>("salary/components");
  const save = useSave<SalaryComponent>("salary/components");
  const choices = useChoices("salary/components", writable);
  const categories = choices.data?.category ?? [];
  const categoryLabel = (v: string) => categories.find((x) => x.value === v)?.label ?? v;

  const [editing, setEditing] = useState<SalaryComponent | "new" | null>(null);
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: EMPTY });
  const errors = form.formState.errors;
  const req = c("required");

  function openForm(item: SalaryComponent | "new") {
    form.reset(
      item === "new"
        ? EMPTY
        : {
            code: item.code,
            name: item.name,
            category: item.category,
            is_taxable: item.is_taxable,
            is_active: item.is_active,
          },
    );
    setEditing(item);
  }

  async function onSubmit(values: Values) {
    const id = editing !== null && editing !== "new" ? editing.id : undefined;
    try {
      await save.mutateAsync({ id, data: values });
      toast.success(c("saved"));
      setEditing(null);
    } catch (e) {
      handleSaveError(form, e);
    }
  }

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>{t("title")}</CardTitle>
          {writable && (
            <Button size="sm" onClick={() => openForm("new")}>
              <Plus className="size-4" />
              {c("add")}
            </Button>
          )}
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-xs text-muted-foreground">{t("wageHint")}</p>
          {list.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : list.isError ? (
            <p className="text-sm text-destructive">{describeError(list.error)}</p>
          ) : list.data.length === 0 ? (
            <p className="text-sm text-muted-foreground">{c("empty")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("code")}</TableHead>
                  <TableHead>{t("name")}</TableHead>
                  <TableHead>{t("category")}</TableHead>
                  <TableHead>{t("taxable")}</TableHead>
                  <TableHead>{t("status")}</TableHead>
                  {writable && <TableHead className="w-20 text-right">{c("actions")}</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {list.data.map((item) => (
                  <TableRow key={item.id}>
                    <TableCell className="font-medium">{item.code}</TableCell>
                    <TableCell>{item.name}</TableCell>
                    <TableCell>{categoryLabel(item.category)}</TableCell>
                    <TableCell>{item.is_taxable ? c("yes") : c("no")}</TableCell>
                    <TableCell>
                      <Badge variant={item.is_active ? "secondary" : "outline"}>
                        {item.is_active ? c("active") : c("inactive")}
                      </Badge>
                    </TableCell>
                    {writable && (
                      <TableCell className="text-right">
                        <Button variant="ghost" size="sm" aria-label={c("edit")} onClick={() => openForm(item)}>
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

      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{editing === "new" ? t("addTitle") : t("editTitle")}</DialogTitle>
          </DialogHeader>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4" noValidate>
            <FormField id="sc-code" label={t("code")} error={fieldError(errors.code, req)}>
              <Input id="sc-code" autoFocus {...form.register("code")} />
            </FormField>
            <FormField id="sc-name" label={t("name")} error={fieldError(errors.name, req)}>
              <Input id="sc-name" {...form.register("name")} />
            </FormField>
            <FormField id="sc-category" label={t("category")} error={fieldError(errors.category, req)}>
              <NativeSelect id="sc-category" disabled={choices.isPending} {...form.register("category")}>
                <option value="">{choices.isPending ? c("loading") : c("choose")}</option>
                {categories.map((x) => (
                  <option key={x.value} value={x.value}>
                    {x.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" className="size-4" {...form.register("is_taxable")} />
              {t("isTaxable")}
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" className="size-4" {...form.register("is_active")} />
              {t("isActive")}
            </label>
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