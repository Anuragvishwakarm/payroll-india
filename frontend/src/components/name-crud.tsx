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
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useList, useRemove, useSave } from "@/lib/crud";
import { ApiError, describeError } from "@/lib/errors";
import { canManage } from "@/lib/roles";
import { useMe } from "@/lib/use-me";

type Item = { id: number | string; name: string };
type Labels = {
  title: string;
  name: string;
  addTitle: string;
  editTitle: string;
  deleteTitle: string;
};

const schema = z.object({ name: z.string().trim().min(1) });
type Values = z.infer<typeof schema>;

/** List + add + rename + delete for any {id, name} resource (departments, designations). */
export function NameCrud({ path, labels }: { path: string; labels: Labels }) {
  const t = useTranslations("common");
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;

  const list = useList<Item>(path);
  const save = useSave<Item>(path);
  const remove = useRemove(path);

  const [editing, setEditing] = useState<Item | "new" | null>(null);
  const [deleting, setDeleting] = useState<Item | null>(null);

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { name: "" },
  });
  const nameError = form.formState.errors.name;

  function openForm(item: Item | "new") {
    form.reset({ name: item === "new" ? "" : item.name });
    setEditing(item);
  }

  async function onSubmit(values: Values) {
    const id = editing !== null && editing !== "new" ? editing.id : undefined;
    try {
      await save.mutateAsync({ id, data: values });
      toast.success(t("saved"));
      setEditing(null);
    } catch (e) {
      if (e instanceof ApiError && e.fields.name) {
        form.setError("name", { message: e.fields.name });
      } else {
        toast.error(describeError(e));
      }
    }
  }

  async function confirmDelete() {
    if (!deleting) return;
    try {
      await remove.mutateAsync(deleting.id);
      toast.success(t("deleted"));
    } catch (e) {
      toast.error(describeError(e));
    } finally {
      setDeleting(null);
    }
  }

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>{labels.title}</CardTitle>
          {writable && (
            <Button size="sm" onClick={() => openForm("new")}>
              <Plus className="size-4" />
              {t("add")}
            </Button>
          )}
        </CardHeader>
        <CardContent>
          {list.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : list.isError ? (
            <p className="text-sm text-destructive">{describeError(list.error)}</p>
          ) : list.data.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("empty")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{labels.name}</TableHead>
                  {writable && <TableHead className="w-28 text-right">{t("actions")}</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {list.data.map((item) => (
                  <TableRow key={item.id}>
                    <TableCell>{item.name}</TableCell>
                    {writable && (
                      <TableCell className="text-right">
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={t("edit")}
                          onClick={() => openForm(item)}
                        >
                          <Pencil className="size-4" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={t("delete")}
                          onClick={() => setDeleting(item)}
                        >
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
            <DialogTitle>{editing === "new" ? labels.addTitle : labels.editTitle}</DialogTitle>
          </DialogHeader>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4" noValidate>
            <div className="space-y-1.5">
              <Label htmlFor={`${path}-name`}>{labels.name}</Label>
              <Input id={`${path}-name`} autoFocus {...form.register("name")} />
              {nameError && (
                <p className="text-sm text-destructive">
                  {nameError.type === "too_small" ? t("required") : nameError.message}
                </p>
              )}
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setEditing(null)}>
                {t("cancel")}
              </Button>
              <Button type="submit" disabled={form.formState.isSubmitting}>
                {t("save")}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={deleting !== null} onOpenChange={(open) => !open && setDeleting(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{labels.deleteTitle}</DialogTitle>
          </DialogHeader>
          <p className="text-sm">{t("confirmDelete", { name: deleting?.name ?? "" })}</p>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDeleting(null)}>
              {t("cancel")}
            </Button>
            <Button variant="destructive" onClick={confirmDelete} disabled={remove.isPending}>
              {t("delete")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}