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
import { useList, useSave } from "@/lib/crud";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import type { LeaveType } from "@/lib/leave-models";
import { canManage } from "@/lib/roles";
import { useMe } from "@/lib/use-me";

const schema = z.object({
  code: z.string().trim().min(1),
  name: z.string().trim().min(1),
  annual_quota: z.string().trim().regex(/^\d+(\.\d)?$/),
  carry_forward_limit: z.string().trim().regex(/^\d+(\.\d)?$/),
  is_paid: z.boolean(),
  is_encashable: z.boolean(),
  is_active: z.boolean(),
});
type Values = z.infer<typeof schema>;
const EMPTY: Values = {
  code: "",
  name: "",
  annual_quota: "0",
  carry_forward_limit: "0",
  is_paid: true,
  is_encashable: false,
  is_active: true,
};

export function LeaveTypes() {
  const t = useTranslations("attendance.types");
  const c = useTranslations("common");
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;
  const list = useList<LeaveType>("attendance/leave-types");
  const save = useSave<LeaveType>("attendance/leave-types");

  const [editing, setEditing] = useState<LeaveType | "new" | null>(null);
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: EMPTY });
  const errors = form.formState.errors;
  const req = c("required");

  function openForm(item: LeaveType | "new") {
    form.reset(
      item === "new"
        ? EMPTY
        : {
            code: item.code,
            name: item.name,
            annual_quota: item.annual_quota,
            carry_forward_limit: item.carry_forward_limit,
            is_paid: item.is_paid,
            is_encashable: item.is_encashable ?? false,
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
                  <TableHead>{t("code")}</TableHead>
                  <TableHead>{t("name")}</TableHead>
                  <TableHead>{t("paid")}</TableHead>
                  <TableHead className="text-right">{t("quota")}</TableHead>
                  <TableHead className="text-right">{t("carry")}</TableHead>
                  <TableHead>{t("encashable")}</TableHead>
                  <TableHead>{t("status")}</TableHead>
                  {writable && <TableHead className="w-16 text-right">{c("actions")}</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {list.data.map((x) => (
                  <TableRow key={x.id}>
                    <TableCell className="font-medium">{x.code}</TableCell>
                    <TableCell>{x.name}</TableCell>
                    <TableCell>{x.is_paid ? c("yes") : c("no")}</TableCell>
                    <TableCell className="text-right">{x.annual_quota}</TableCell>
                    <TableCell className="text-right">{x.carry_forward_limit}</TableCell>
                    <TableCell>{x.is_encashable ? c("yes") : c("no")}</TableCell>
                    <TableCell>
                      <Badge variant={x.is_active ? "secondary" : "outline"}>
                        {x.is_active ? c("active") : c("inactive")}
                      </Badge>
                    </TableCell>
                    {writable && (
                      <TableCell className="text-right">
                        <Button variant="ghost" size="sm" aria-label={c("edit")} onClick={() => openForm(x)}>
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
            <FormField id="lt-code" label={t("code")} error={fieldError(errors.code, req)}>
              <Input id="lt-code" autoFocus {...form.register("code")} />
            </FormField>
            <FormField id="lt-name" label={t("name")} error={fieldError(errors.name, req)}>
              <Input id="lt-name" {...form.register("name")} />
            </FormField>
            <FormField id="lt-quota" label={t("quota")} error={fieldError(errors.annual_quota, req, t("invalidDays"))}>
              <Input id="lt-quota" inputMode="decimal" {...form.register("annual_quota")} />
            </FormField>
            <FormField
              id="lt-carry"
              label={t("carry")}
              hint={t("carryHint")}
              error={fieldError(errors.carry_forward_limit, req, t("invalidDays"))}
            >
              <Input id="lt-carry" inputMode="decimal" {...form.register("carry_forward_limit")} />
            </FormField>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" className="size-4" {...form.register("is_paid")} />
              {t("paid")}
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" className="size-4" {...form.register("is_encashable")} />
              {t("encashable")}
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" className="size-4" {...form.register("is_active")} />
              {t("active")}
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