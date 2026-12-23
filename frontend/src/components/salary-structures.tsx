"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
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
import { Textarea } from "@/components/ui/textarea";
import { FormField } from "@/components/form-field";
import { useList, useSave } from "@/lib/crud";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import { canManage } from "@/lib/roles";
import type { SalaryStructure } from "@/lib/salary-types";
import { useMe } from "@/lib/use-me";

const schema = z.object({
  name: z.string().trim().min(1),
  description: z.string().trim(),
  is_active: z.boolean(),
});
type Values = z.infer<typeof schema>;

const EMPTY: Values = { name: "", description: "", is_active: true };

export function SalaryStructures() {
  const t = useTranslations("salary.structures");
  const c = useTranslations("common");
  const router = useRouter();
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;

  const list = useList<SalaryStructure>("salary/structures");
  const save = useSave<SalaryStructure>("salary/structures");

  const [editing, setEditing] = useState<SalaryStructure | "new" | null>(null);
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: EMPTY });
  const errors = form.formState.errors;
  const req = c("required");

  function openForm(item: SalaryStructure | "new") {
    form.reset(
      item === "new"
        ? EMPTY
        : { name: item.name, description: item.description, is_active: item.is_active },
    );
    setEditing(item);
  }

  async function onSubmit(values: Values) {
    const isNew = editing === "new";
    const id = editing !== null && editing !== "new" ? editing.id : undefined;
    try {
      const saved = await save.mutateAsync({ id, data: values });
      toast.success(c("saved"));
      setEditing(null);
      if (isNew) router.push(`/salary/structures/${saved.id}`); // go and add its lines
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
        <CardContent>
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
                  <TableHead>{t("name")}</TableHead>
                  <TableHead>{t("description")}</TableHead>
                  <TableHead>{t("lines")}</TableHead>
                  <TableHead>{t("status")}</TableHead>
                  {writable && <TableHead className="w-20 text-right">{c("actions")}</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {list.data.map((s) => (
                  <TableRow key={s.id}>
                    <TableCell>
                      <Link href={`/salary/structures/${s.id}`} className="font-medium hover:underline">
                        {s.name}
                      </Link>
                    </TableCell>
                    <TableCell className="max-w-xs truncate">{s.description || "-"}</TableCell>
                    <TableCell>{s.lines.length}</TableCell>
                    <TableCell>
                      <Badge variant={s.is_active ? "secondary" : "outline"}>
                        {s.is_active ? c("active") : c("inactive")}
                      </Badge>
                    </TableCell>
                    {writable && (
                      <TableCell className="text-right">
                        <Button variant="ghost" size="sm" aria-label={c("edit")} onClick={() => openForm(s)}>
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
            <FormField id="ss-name" label={t("name")} error={fieldError(errors.name, req)}>
              <Input id="ss-name" autoFocus {...form.register("name")} />
            </FormField>
            <FormField id="ss-desc" label={t("description")} error={fieldError(errors.description, req)}>
              <Textarea id="ss-desc" rows={3} {...form.register("description")} />
            </FormField>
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