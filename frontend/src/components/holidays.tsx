"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { FormField } from "@/components/form-field";
import { NativeSelect } from "@/components/native-select";
import { useList, useRemove, useSave } from "@/lib/crud";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import { toId } from "@/lib/ids";
import type { Branch, Id } from "@/lib/models";
import { canManage } from "@/lib/roles";
import { useMe } from "@/lib/use-me";

type Holiday = { id: Id; date: string; name: string; branch: Id | null };

const DAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];

const schema = z.object({
  date: z.string().min(1),
  name: z.string().trim().min(1),
  branch: z.string(),
});
type Values = z.infer<typeof schema>;

export function HolidaysCrud() {
  const t = useTranslations("org.holidays");
  const d = useTranslations("org.days");
  const c = useTranslations("common");
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;

  const thisYear = new Date().getFullYear();
  const [year, setYear] = useState(thisYear);
  const list = useList<Holiday>("attendance/holidays");
  const branches = useList<Branch>("branches");
  const save = useSave<Holiday>("attendance/holidays");
  const remove = useRemove("attendance/holidays");

  const [editing, setEditing] = useState<Holiday | "new" | null>(null);
  const [deleting, setDeleting] = useState<Holiday | null>(null);
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { date: "", name: "", branch: "" } });
  const errors = form.formState.errors;
  const req = c("required");

  const all = list.data ?? [];
  const years = Array.from(
    new Set([thisYear - 1, thisYear, thisYear + 1, year, ...all.map((h) => Number(h.date.slice(0, 4)))]),
  ).sort((a, b) => a - b);
  const rows = all.filter((h) => h.date.startsWith(`${year}-`));
  const branchName = (id: Id | null) =>
    id === null ? t("allBranches") : (branches.data?.find((b) => String(b.id) === String(id))?.name ?? String(id));
  const weekday = (iso: string) => d(DAY_KEYS[(new Date(`${iso}T00:00:00`).getDay() + 6) % 7]);

  function openForm(item: Holiday | "new") {
    form.reset(
      item === "new"
        ? { date: `${year}-01-01`, name: "", branch: "" }
        : { date: item.date, name: item.name, branch: item.branch === null ? "" : String(item.branch) },
    );
    setEditing(item);
  }

  async function onSubmit(v: Values) {
    const id = editing !== null && editing !== "new" ? editing.id : undefined;
    try {
      await save.mutateAsync({ id, data: { date: v.date, name: v.name, branch: v.branch ? toId(v.branch) : null } });
      toast.success(c("saved"));
      setEditing(null);
    } catch (e) {
      handleSaveError(form, e);
    }
  }

  async function confirmDelete() {
    if (!deleting) return;
    try {
      await remove.mutateAsync(deleting.id);
      toast.success(c("deleted"));
    } catch (e) {
      toast.error(describeError(e));
    } finally {
      setDeleting(null);
    }
  }

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle>{t("title")}</CardTitle>
          <div className="flex items-center gap-2">
            <NativeSelect aria-label={t("year")} value={String(year)} onChange={(e) => setYear(Number(e.target.value))}>
              {years.map((y) => (
                <option key={y} value={String(y)}>
                  {y}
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
          ) : rows.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("none")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("date")}</TableHead>
                  <TableHead>{t("day")}</TableHead>
                  <TableHead>{t("name")}</TableHead>
                  <TableHead>{t("appliesTo")}</TableHead>
                  {writable && <TableHead className="w-28 text-right">{c("actions")}</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((h) => (
                  <TableRow key={h.id}>
                    <TableCell className="whitespace-nowrap">{h.date}</TableCell>
                    <TableCell>{weekday(h.date)}</TableCell>
                    <TableCell className="font-medium">{h.name}</TableCell>
                    <TableCell>{branchName(h.branch)}</TableCell>
                    {writable && (
                      <TableCell className="text-right">
                        <Button variant="ghost" size="sm" aria-label={c("edit")} onClick={() => openForm(h)}>
                          <Pencil className="size-4" />
                        </Button>
                        <Button variant="ghost" size="sm" aria-label={c("delete")} onClick={() => setDeleting(h)}>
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

      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{editing === "new" ? t("addTitle") : t("editTitle")}</DialogTitle>
          </DialogHeader>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4" noValidate>
            <FormField id="h-date" label={t("date")} error={fieldError(errors.date, req)}>
              <Input id="h-date" type="date" {...form.register("date")} />
            </FormField>
            <FormField id="h-name" label={t("name")} error={fieldError(errors.name, req)}>
              <Input id="h-name" autoFocus {...form.register("name")} />
            </FormField>
            <FormField id="h-branch" label={t("appliesTo")} error={fieldError(errors.branch, req)}>
              <NativeSelect id="h-branch" {...form.register("branch")}>
                <option value="">{t("allBranches")}</option>
                {(branches.data ?? []).map((b) => (
                  <option key={b.id} value={String(b.id)}>
                    {b.name}
                  </option>
                ))}
              </NativeSelect>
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

      <Dialog open={deleting !== null} onOpenChange={(open) => !open && setDeleting(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("deleteTitle")}</DialogTitle>
          </DialogHeader>
          <p className="text-sm">{c("confirmDelete", { name: deleting?.name ?? "" })}</p>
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