"use client";

import { useState } from "react";
import Link from "next/link";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Trash2 } from "lucide-react";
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
import { useChoices } from "@/lib/choices";
import { useList } from "@/lib/crud";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import { toId } from "@/lib/ids";
import type { Id } from "@/lib/models";
import { canManage } from "@/lib/roles";
import type { SalaryComponent, SalaryStructure, StructureLine } from "@/lib/salary-types";
import { useMe } from "@/lib/use-me";

const schema = z.object({
  component: z.string().min(1),
  calc_type: z.string().min(1),
  value: z.string().trim().regex(/^\d+(\.\d{1,2})?$/),
  order: z.string().trim().regex(/^\d+$/),
});
type Values = z.infer<typeof schema>;

function showValue(line: StructureLine): string {
  if (line.calc_type === "balance") return "-";
  if (line.calc_type === "fixed") return `Rs ${line.value}`;
  return `${line.value}%`;
}

export function StructureDetail({ id }: { id: string }) {
  const t = useTranslations("salary.lines");
  const c = useTranslations("common");
  const qc = useQueryClient();
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;

  const structure = useQuery({
    queryKey: ["structure", id],
    queryFn: () => api<SalaryStructure>(`salary/structures/${id}`),
  });
  const components = useList<SalaryComponent>("salary/components");
  const choices = useChoices("salary/structure-lines", writable);
  const calcTypes = choices.data?.calc_type ?? [];
  const calcLabel = (v: string) => calcTypes.find((x) => x.value === v)?.label ?? v;

  const [editing, setEditing] = useState<StructureLine | "new" | null>(null);
  const [deleting, setDeleting] = useState<StructureLine | null>(null);
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { component: "", calc_type: "fixed", value: "0", order: "1" },
  });
  const errors = form.formState.errors;
  const req = c("required");

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["structure", id] });
    qc.invalidateQueries({ queryKey: ["salary/structures"] });
  };
  const save = useMutation({
    mutationFn: ({ lineId, data }: { lineId?: Id; data: Record<string, unknown> }) =>
      lineId === undefined
        ? api<StructureLine>("salary/structure-lines", { method: "POST", json: data })
        : api<StructureLine>(`salary/structure-lines/${lineId}`, { method: "PATCH", json: data }),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (lineId: Id) => api<void>(`salary/structure-lines/${lineId}`, { method: "DELETE" }),
    onSuccess: refresh,
  });

  if (structure.isPending || components.isPending) return <Skeleton className="h-64 w-full" />;
  if (structure.isError || components.isError) {
    return (
      <p className="text-sm text-destructive">
        {describeError(structure.error ?? components.error)}
      </p>
    );
  }

  const lines = [...structure.data.lines].sort((a, b) => a.order - b.order || Number(a.id) - Number(b.id));
  const allComponents = components.data;
  const componentName = (cid: Id) => {
    const found = allComponents.find((x) => String(x.id) === String(cid));
    return found ? `${found.name} (${found.code})` : String(cid);
  };

  // A component can be used once per structure.
  const editingId = editing !== null && editing !== "new" ? String(editing.id) : null;
  const usedIds = new Set(lines.filter((l) => String(l.id) !== editingId).map((l) => String(l.component)));
  const selectable = allComponents.filter((x) => x.is_active && !usedIds.has(String(x.id)));
  const currentComponent = form.getValues("component");
  const options =
    currentComponent && !selectable.some((x) => String(x.id) === currentComponent)
      ? [...selectable, ...allComponents.filter((x) => String(x.id) === currentComponent)]
      : selectable;

  function openForm(item: StructureLine | "new") {
    if (item === "new") {
      const next = Math.max(0, ...lines.map((l) => l.order)) + 1;
      form.reset({ component: "", calc_type: "fixed", value: "0", order: String(next) });
    } else {
      form.reset({
        component: String(item.component),
        calc_type: item.calc_type,
        value: item.value,
        order: String(item.order),
      });
    }
    setEditing(item);
  }

  async function onSubmit(values: Values) {
    const lineId = editing !== null && editing !== "new" ? editing.id : undefined;
    try {
      await save.mutateAsync({
        lineId,
        data: {
          structure: toId(id),
          component: toId(values.component),
          calc_type: values.calc_type,
          value: values.value,
          order: Number(values.order),
        },
      });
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
    <div className="space-y-4">
      <div>
        <Link href="/salary" className="text-sm text-muted-foreground hover:underline">
          {t("back")}
        </Link>
        <div className="mt-1 flex items-center gap-2">
          <h1 className="text-xl font-semibold">{structure.data.name}</h1>
          <Badge variant={structure.data.is_active ? "secondary" : "outline"}>
            {structure.data.is_active ? c("active") : c("inactive")}
          </Badge>
        </div>
        {structure.data.description && (
          <p className="text-sm text-muted-foreground">{structure.data.description}</p>
        )}
      </div>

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
          <p className="text-xs text-muted-foreground">{t("rule")}</p>
          {lines.length === 0 ? (
            <p className="text-sm text-muted-foreground">{c("empty")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-16">{t("order")}</TableHead>
                  <TableHead>{t("component")}</TableHead>
                  <TableHead>{t("calcType")}</TableHead>
                  <TableHead>{t("value")}</TableHead>
                  {writable && <TableHead className="w-28 text-right">{c("actions")}</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {lines.map((l) => (
                  <TableRow key={l.id}>
                    <TableCell>{l.order}</TableCell>
                    <TableCell>{componentName(l.component)}</TableCell>
                    <TableCell>{calcLabel(l.calc_type)}</TableCell>
                    <TableCell>{showValue(l)}</TableCell>
                    {writable && (
                      <TableCell className="text-right">
                        <Button variant="ghost" size="sm" aria-label={c("edit")} onClick={() => openForm(l)}>
                          <Pencil className="size-4" />
                        </Button>
                        <Button variant="ghost" size="sm" aria-label={c("delete")} onClick={() => setDeleting(l)}>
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
            <FormField
              id="sl-component"
              label={t("component")}
              hint={options.length === 0 ? t("noComponents") : undefined}
              error={fieldError(errors.component, req)}
            >
              <NativeSelect id="sl-component" {...form.register("component")}>
                <option value="">{c("choose")}</option>
                {options.map((x) => (
                  <option key={x.id} value={String(x.id)}>
                    {x.name} ({x.code})
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="sl-calc" label={t("calcType")} error={fieldError(errors.calc_type, req)}>
              <NativeSelect id="sl-calc" disabled={choices.isPending} {...form.register("calc_type")}>
                {calcTypes.map((x) => (
                  <option key={x.value} value={x.value}>
                    {x.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField
              id="sl-value"
              label={t("value")}
              hint={t("valueHint")}
              error={fieldError(errors.value, req, t("invalidAmount"))}
            >
              <Input id="sl-value" inputMode="decimal" {...form.register("value")} />
            </FormField>
            <FormField
              id="sl-order"
              label={t("order")}
              hint={t("orderHint")}
              error={fieldError(errors.order, req, t("invalidOrder"))}
            >
              <Input id="sl-order" inputMode="numeric" {...form.register("order")} />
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
          <p className="text-sm">
            {c("confirmDelete", { name: deleting ? componentName(deleting.component) : "" })}
          </p>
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
    </div>
  );
}