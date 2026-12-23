"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Pencil, Plus, RotateCcw, X } from "lucide-react";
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
import { isExited } from "@/lib/employee-label";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import { toId } from "@/lib/ids";
import { money } from "@/lib/money";
import { canManage } from "@/lib/roles";
import { currentTaxYear, MONEY_RE, type Declaration, type DeductionCategory } from "@/lib/tax";
import { useEmployeeNames } from "@/lib/use-employees";
import { useMe } from "@/lib/use-me";

type Action = "verify" | "reject" | "unverify";
type Cat = DeductionCategory & { name?: string };

const schema = z.object({
  employee: z.string(),
  category: z.string(),
  declared_amount: z.string().trim().regex(MONEY_RE),
  remarks: z.string().trim(),
});
type Values = z.infer<typeof schema>;
const EMPTY: Values = { employee: "", category: "", declared_amount: "", remarks: "" };

export function TaxDeclarations() {
  const ta = useTranslations("tax");
  const t = useTranslations("tax.declarations");
  const c = useTranslations("common");
  const qc = useQueryClient();
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;
  const { employees, nameOf } = useEmployeeNames();

  const [year, setYear] = useState(String(currentTaxYear()));
  const [status, setStatus] = useState("pending");
  const [emp, setEmp] = useState("");
  const [dlg, setDlg] = useState<{ action: Action; item: Declaration } | null>(null);
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const [editing, setEditing] = useState<Declaration | "new" | null>(null);

  const validYear = /^\d{4}$/.test(year);
  const list = useQuery({
    queryKey: ["tax/declarations", year, emp],
    enabled: validYear,
    queryFn: () => api<Declaration[]>(`tax/declarations?tax_year=${year}${emp ? `&employee=${emp}` : ""}`),
  });
  const cats = useQuery({
    queryKey: ["tax/deduction-categories"],
    enabled: writable,
    queryFn: () => api<Cat[]>("tax/deduction-categories"),
  });
  const catName = (code: string) => cats.data?.find((x) => x.code === code)?.name ?? "";

  const act = useMutation({
    mutationFn: ({ action, id, body }: { action: Action; id: Declaration["id"]; body: Record<string, unknown> }) =>
      api<Declaration>(`tax/declarations/${id}/${action}`, { method: "POST", json: body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["tax/declarations"] }),
  });
  const saveDecl = useMutation({
    mutationFn: ({ id, data }: { id?: Declaration["id"]; data: Record<string, unknown> }) =>
      id === undefined
        ? api<Declaration>("tax/declarations", { method: "POST", json: data })
        : api<Declaration>(`tax/declarations/${id}`, { method: "PATCH", json: data }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["tax/declarations"] }),
  });

  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: EMPTY });
  const errors = form.formState.errors;
  const req = c("required");
  const chosenEmployee = form.watch("employee");
  const usedCats = new Set((list.data ?? []).filter((d) => String(d.employee) === chosenEmployee).map((d) => d.category));

  function open(action: Action, item: Declaration) {
    setAmount(item.declared_amount);
    setNote("");
    setDlg({ action, item });
  }

  function openForm(item: Declaration | "new") {
    form.reset(
      item === "new"
        ? { ...EMPTY, employee: emp }
        : { employee: String(item.employee), category: item.category, declared_amount: item.declared_amount, remarks: item.remarks },
    );
    setEditing(item);
  }

  async function onSave(v: Values) {
    const isNew = editing === "new";
    if (isNew && !v.employee) return form.setError("employee", { message: req });
    if (isNew && !v.category) return form.setError("category", { message: req });
    try {
      await saveDecl.mutateAsync({
        id: editing !== null && editing !== "new" ? editing.id : undefined,
        data: isNew
          ? { employee: toId(v.employee), tax_year: Number(year), category: v.category, declared_amount: v.declared_amount, remarks: v.remarks }
          : { declared_amount: v.declared_amount, remarks: v.remarks },
      });
      toast.success(c("saved"));
      setEditing(null);
    } catch (e) {
      handleSaveError(form, e);
    }
  }

  async function submit() {
    if (!dlg) return;
    const body: Record<string, unknown> = {};
    if (dlg.action === "verify") {
      if (amount.trim() !== "") {
        if (!MONEY_RE.test(amount.trim())) return void toast.error(t("invalidAmount"));
        if (Number(amount) > Number(dlg.item.declared_amount)) return void toast.error(t("tooHigh"));
        body.verified_amount = amount.trim();
      }
      body.note = note;
    } else if (dlg.action === "reject") {
      if (!note.trim()) return void toast.error(t("noteRequired"));
      body.note = note;
    }
    try {
      await act.mutateAsync({ action: dlg.action, id: dlg.item.id, body });
      toast.success(t(`done.${dlg.action}`));
      setDlg(null);
    } catch (e) {
      toast.error(describeError(e));
    }
  }

  const rows = (list.data ?? [])
    .filter((d) => !status || d.status === status)
    .sort((a, b) => nameOf(a.employee).localeCompare(nameOf(b.employee)) || a.category.localeCompare(b.category));

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle>{t("title")}</CardTitle>
          <div className="flex flex-wrap items-center gap-2">
            <Input type="number" aria-label={ta("year")} className="w-24" value={year} onChange={(e) => setYear(e.target.value)} />
            <NativeSelect aria-label={ta("employee")} value={emp} onChange={(e) => setEmp(e.target.value)}>
              <option value="">{ta("allEmployees")}</option>
              {employees.map((e) => (
                <option key={e.id} value={String(e.id)}>
                  {nameOf(e.id)}
                </option>
              ))}
            </NativeSelect>
            <NativeSelect aria-label={ta("statusLabel")} value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">{ta("allStatuses")}</option>
              {["pending", "verified", "rejected"].map((s) => (
                <option key={s} value={s}>
                  {ta(`statusValues.${s}`)}
                </option>
              ))}
            </NativeSelect>
            {writable && (
              <Button size="sm" disabled={!validYear} onClick={() => openForm("new")}>
                <Plus className="size-4" />
                {t("add")}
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
          ) : rows.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("none")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{ta("employee")}</TableHead>
                  <TableHead>{t("category")}</TableHead>
                  <TableHead className="text-right">{t("declared")}</TableHead>
                  <TableHead className="text-right">{t("verified")}</TableHead>
                  <TableHead>{ta("statusLabel")}</TableHead>
                  <TableHead>{t("remarks")}</TableHead>
                  {writable && <TableHead className="w-40 text-right">{c("actions")}</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((d) => (
                  <TableRow key={d.id}>
                    <TableCell className="font-medium">{nameOf(d.employee)}</TableCell>
                    <TableCell>
                      {d.category}
                      {catName(d.category) && <span className="block text-xs text-muted-foreground">{catName(d.category)}</span>}
                    </TableCell>
                    <TableCell className="text-right">{money(d.declared_amount)}</TableCell>
                    <TableCell className="text-right">{money(d.verified_amount)}</TableCell>
                    <TableCell>
                      <Badge variant={d.status === "verified" ? "secondary" : d.status === "rejected" ? "destructive" : "outline"}>
                        {ta(`statusValues.${d.status}`)}
                      </Badge>
                    </TableCell>
                    <TableCell className="max-w-48 truncate">
                      {d.remarks || "-"}
                      {d.verifier_note && <span className="block text-xs text-muted-foreground">{d.verifier_note}</span>}
                    </TableCell>
                    {writable && (
                      <TableCell className="text-right">
                        {d.status !== "verified" && (
                          <Button variant="ghost" size="sm" aria-label={c("edit")} onClick={() => openForm(d)}>
                            <Pencil className="size-4" />
                          </Button>
                        )}
                        {d.status !== "verified" && (
                          <Button variant="ghost" size="sm" aria-label={t("verify")} onClick={() => open("verify", d)}>
                            <Check className="size-4" />
                          </Button>
                        )}
                        {d.status !== "rejected" && (
                          <Button variant="ghost" size="sm" aria-label={t("reject")} onClick={() => open("reject", d)}>
                            <X className="size-4" />
                          </Button>
                        )}
                        {d.status !== "pending" && (
                          <Button variant="ghost" size="sm" aria-label={t("unverify")} onClick={() => open("unverify", d)}>
                            <RotateCcw className="size-4" />
                          </Button>
                        )}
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
          <form onSubmit={form.handleSubmit(onSave)} className="space-y-4" noValidate>
            <p className="text-xs text-muted-foreground">{t("staffHint", { year })}</p>
            {editing === "new" ? (
              <>
                <FormField id="td-employee" label={ta("employee")} error={fieldError(errors.employee, req)}>
                  <NativeSelect id="td-employee" {...form.register("employee")}>
                    <option value="">{c("choose")}</option>
                    {employees
                      .filter((e) => !isExited(e))
                      .map((e) => (
                        <option key={e.id} value={String(e.id)}>
                          {nameOf(e.id)}
                        </option>
                      ))}
                  </NativeSelect>
                </FormField>
                <FormField id="td-category" label={t("category")} error={fieldError(errors.category, req)}>
                  <NativeSelect id="td-category" {...form.register("category")}>
                    <option value="">{cats.isPending ? c("loading") : c("choose")}</option>
                    {(cats.data ?? [])
                      .filter((x) => !usedCats.has(x.code))
                      .map((x) => (
                        <option key={x.code} value={x.code}>
                          {x.code}
                          {x.name ? ` - ${x.name}` : ""}
                          {x.annual_limit ? ` (${t("limit", { amount: money(x.annual_limit) })})` : ""}
                          {!x.allowed_new ? ` - ${t("oldOnly")}` : ""}
                        </option>
                      ))}
                  </NativeSelect>
                </FormField>
              </>
            ) : (
              <p className="text-sm">
                {nameOf(editing?.employee ?? 0)}: {editing?.category} {editing ? catName(editing.category) : ""}
              </p>
            )}
            <FormField id="td-declared" label={t("declared")} error={fieldError(errors.declared_amount, req, t("invalidAmount"))}>
              <Input id="td-declared" inputMode="decimal" {...form.register("declared_amount")} />
            </FormField>
            <FormField id="td-remarks" label={t("remarks")} error={fieldError(errors.remarks, req)}>
              <Input id="td-remarks" {...form.register("remarks")} />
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

      <Dialog open={dlg !== null} onOpenChange={(o) => !o && setDlg(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{dlg ? t(`title_${dlg.action}`) : ""}</DialogTitle>
          </DialogHeader>
          {dlg && (
            <div className="space-y-3">
              <p className="text-sm">
                {nameOf(dlg.item.employee)}: {dlg.item.category}
                {catName(dlg.item.category) ? ` (${catName(dlg.item.category)})` : ""}, {t("declared")} {money(dlg.item.declared_amount)}
              </p>
              {dlg.action === "verify" && (
                <div className="space-y-1">
                  <label className="text-sm font-medium" htmlFor="td-amount">
                    {t("amountLabel")}
                  </label>
                  <Input id="td-amount" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
                  <p className="text-xs text-muted-foreground">{t("amountHint")}</p>
                </div>
              )}
              {dlg.action !== "unverify" ? (
                <Input
                  placeholder={dlg.action === "reject" ? t("noteRequiredPlaceholder") : t("notePlaceholder")}
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                />
              ) : (
                <p className="text-sm text-muted-foreground">{t("unverifyText")}</p>
              )}
              <p className="text-xs text-muted-foreground">{t("recalcHint")}</p>
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setDlg(null)}>
              {c("cancel")}
            </Button>
            <Button onClick={submit} disabled={act.isPending}>
              {dlg ? t(dlg.action) : ""}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}