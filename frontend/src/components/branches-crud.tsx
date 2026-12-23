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
import { Textarea } from "@/components/ui/textarea";
import { FormField } from "@/components/form-field";
import { NativeSelect } from "@/components/native-select";
import { useChoices } from "@/lib/choices";
import { useList, useSave } from "@/lib/crud";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import type { Branch } from "@/lib/models";
import { canManage } from "@/lib/roles";
import { useMe } from "@/lib/use-me";

const schema = z.object({
  name: z.string().trim().min(1),
  state: z.string().min(1),
  pt_registration_number: z.string().trim(),
  address: z.string().trim(),
  is_active: z.boolean(),
  weekly_offs: z.array(z.number()).max(6),
});
type Values = z.infer<typeof schema>;

const EMPTY: Values = {
  name: "",
  state: "",
  pt_registration_number: "",
  address: "",
  is_active: true,
  weekly_offs: [6],
};

const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]; // index = weekday number, 0 = Monday

export function BranchesCrud() {
  const t = useTranslations("org.branches");
  const c = useTranslations("common");
  const d = useTranslations("org.days");
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;

  const list = useList<Branch>("branches");
  const save = useSave<Branch>("branches");
  const choices = useChoices("branches", writable);
  const states = choices.data?.state ?? [];
  const stateLabel = (value: string) => states.find((s) => s.value === value)?.label ?? value;
  const offsText = (offs: number[]) =>
    offs.length ? [...offs].sort((a, b) => a - b).map((n) => d(DAYS[n])).join(", ") : t("noWeeklyOff");

  const [editing, setEditing] = useState<Branch | "new" | null>(null);
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: EMPTY });
  const errors = form.formState.errors;
  const weeklyOffs = form.watch("weekly_offs");
  const req = c("required");

  function openForm(item: Branch | "new") {
    form.reset(
      item === "new"
        ? EMPTY
        : {
            name: item.name,
            state: item.state,
            pt_registration_number: item.pt_registration_number,
            address: item.address,
            is_active: item.is_active,
            weekly_offs: item.weekly_offs ?? [6],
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
                  <TableHead>{t("state")}</TableHead>
                  <TableHead>{t("ptNumber")}</TableHead>
                  <TableHead>{t("weeklyOff")}</TableHead>
                  <TableHead>{t("status")}</TableHead>
                  {writable && <TableHead className="w-20 text-right">{c("actions")}</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {list.data.map((b) => (
                  <TableRow key={b.id}>
                    <TableCell>{b.name}</TableCell>
                    <TableCell>{stateLabel(b.state)}</TableCell>
                    <TableCell>{b.pt_registration_number || "-"}</TableCell>
                    <TableCell>{offsText(b.weekly_offs ?? [])}</TableCell>
                    <TableCell>
                      <Badge variant={b.is_active ? "secondary" : "outline"}>
                        {b.is_active ? c("active") : c("inactive")}
                      </Badge>
                    </TableCell>
                    {writable && (
                      <TableCell className="text-right">
                        <Button variant="ghost" size="sm" aria-label={c("edit")} onClick={() => openForm(b)}>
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
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>{editing === "new" ? t("addTitle") : t("editTitle")}</DialogTitle>
          </DialogHeader>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4" noValidate>
            <FormField id="b-name" label={t("name")} error={fieldError(errors.name, req)}>
              <Input id="b-name" autoFocus {...form.register("name")} />
            </FormField>
            <FormField
              id="b-state"
              label={t("state")}
              hint={t("stateHint")}
              error={fieldError(errors.state, req)}
            >
              <NativeSelect id="b-state" disabled={choices.isPending} {...form.register("state")}>
                <option value="">{choices.isPending ? c("loading") : c("choose")}</option>
                {states.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField
              id="b-pt"
              label={t("ptNumber")}
              error={fieldError(errors.pt_registration_number, req)}
            >
              <Input id="b-pt" {...form.register("pt_registration_number")} />
            </FormField>
            <FormField id="b-address" label={t("address")} error={fieldError(errors.address, req)}>
              <Textarea id="b-address" rows={3} {...form.register("address")} />
            </FormField>
            <fieldset id="b-weekly" className="space-y-1.5">
              <legend className="text-sm font-medium">{t("weeklyOff")}</legend>
              <div className="flex flex-wrap gap-3">
                {DAYS.map((key, n) => (
                  <label key={key} className="flex items-center gap-1.5 text-sm">
                    <input
                      type="checkbox"
                      className="size-4"
                      checked={weeklyOffs.includes(n)}
                      disabled={!weeklyOffs.includes(n) && weeklyOffs.length >= 6}
                      onChange={(e) =>
                        form.setValue(
                          "weekly_offs",
                          e.target.checked
                            ? [...weeklyOffs, n].sort((x, y) => x - y)
                            : weeklyOffs.filter((x) => x !== n),
                          { shouldDirty: true },
                        )
                      }
                    />
                    {d(key)}
                  </label>
                ))}
              </div>
              <p className="text-xs text-muted-foreground">{t("weeklyOffHint")}</p>
              {errors.weekly_offs?.message && (
                <p className="text-sm text-destructive">{String(errors.weekly_offs.message)}</p>
              )}
            </fieldset>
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