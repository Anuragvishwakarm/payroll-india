"use client";

import { useState } from "react";
import Link from "next/link";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Calculator, Check, Download, Lock, Pencil, Plus, RotateCcw, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { FormField } from "@/components/form-field";
import { NativeSelect } from "@/components/native-select";
import { RunStatusBadge } from "@/components/run-status-badge";
import { SettlementFormDialog } from "@/components/settlement-form";
import { api, download } from "@/lib/api";
import { useChoices } from "@/lib/choices";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import { issueText } from "@/lib/issue-text";
import { money } from "@/lib/money";
import { dateTime, monthLabel } from "@/lib/month";
import { canApprove, canPrepare } from "@/lib/payroll-roles";
import { EDITABLE, type Settlement, type SettlementItem } from "@/lib/settlement-types";
import { MONEY_RE } from "@/lib/tax";
import { useMe } from "@/lib/use-me";

const itemSchema = z.object({
  kind: z.string().min(1),
  name: z.string().trim().min(1),
  amount: z.string().trim().regex(MONEY_RE),
  is_taxable: z.boolean(),
  note: z.string().trim(),
});
type ItemValues = z.infer<typeof itemSchema>;
const EMPTY_ITEM: ItemValues = { kind: "", name: "", amount: "", is_taxable: true, note: "" };

type Confirm = "approve" | "lock" | "reopen";

export function SettlementDetail({ id }: { id: string }) {
  const t = useTranslations("settlements");
  const c = useTranslations("common");
  const qc = useQueryClient();
  const { data: me } = useMe();
  const prepare = me ? canPrepare(me.role) : false;
  const approve = me ? canApprove(me.role) : false;

  const q = useQuery({ queryKey: ["settlement", id], queryFn: () => api<Settlement>(`settlements/records/${id}`) });
  const reasonChoices = useChoices("settlements/records", prepare);
  const kindChoices = useChoices("settlements/items", prepare);
  const kinds = kindChoices.data?.kind ?? [];
  const kindLabel = (v: string) => kinds.find((k) => k.value === v)?.label ?? t(`kinds.${v}`);

  const [editingForm, setEditingForm] = useState(false);
  const [confirm, setConfirm] = useState<Confirm | null>(null);
  const [waiving, setWaiving] = useState(false);
  const [note, setNote] = useState("");
  const [item, setItem] = useState<SettlementItem | "new" | null>(null);
  const [removing, setRemoving] = useState<SettlementItem | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const itemForm = useForm<ItemValues>({ resolver: zodResolver(itemSchema), defaultValues: EMPTY_ITEM });
  const ie = itemForm.formState.errors;
  const req = c("required");

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["settlement", id] });
    qc.invalidateQueries({ queryKey: ["settlements/records"] });
  };
  const act = useMutation({
    mutationFn: ({ action, body }: { action: string; body?: Record<string, unknown> }) =>
      api<Settlement>(`settlements/records/${id}/${action}`, { method: "POST", json: body ?? {} }),
    onSuccess: refresh,
  });
  const saveItem = useMutation({
    mutationFn: ({ itemId, data }: { itemId?: SettlementItem["id"]; data: Record<string, unknown> }) =>
      itemId === undefined
        ? api<SettlementItem>("settlements/items", { method: "POST", json: data })
        : api<SettlementItem>(`settlements/items/${itemId}`, { method: "PATCH", json: data }),
    onSuccess: refresh,
  });
  const removeItem = useMutation({
    mutationFn: (itemId: SettlementItem["id"]) => api<void>(`settlements/items/${itemId}`, { method: "DELETE" }),
    onSuccess: refresh,
  });

  if (q.isPending) return <Skeleton className="h-64 w-full" />;
  if (q.isError) return <p className="text-sm text-destructive">{describeError(q.error)}</p>;

  const s = q.data;
  const editable = EDITABLE.includes(s.status);
  const filesOpen = s.status === "approved" || s.status === "locked";
  const reason = reasonChoices.data?.exit_reason?.find((r) => r.value === s.exit_reason)?.label ?? s.exit_reason;
  const recoverable = Number(s.net_payable) < 0;

  async function run(action: string, body?: Record<string, unknown>) {
    try {
      await act.mutateAsync({ action, body });
      toast.success(t(`done.${action}`));
    } catch (e) {
      toast.error(describeError(e));
    } finally {
      setConfirm(null);
      setWaiving(false);
    }
  }

  async function getFile(key: string, path: string, fallback: string) {
    setBusy(key);
    try {
      await download(path, fallback);
    } catch (e) {
      toast.error(describeError(e));
    } finally {
      setBusy(null);
    }
  }

  function openItem(x: SettlementItem | "new") {
    itemForm.reset(x === "new" ? EMPTY_ITEM : { kind: x.kind, name: x.name, amount: x.amount, is_taxable: x.is_taxable, note: x.note });
    setItem(x);
  }

  async function onItem(v: ItemValues) {
    if (Number(v.amount) <= 0) return itemForm.setError("amount", { message: t("items.positive") });
    try {
      await saveItem.mutateAsync({
        itemId: item !== null && item !== "new" ? item.id : undefined,
        data: { settlement: s.id, kind: v.kind, name: v.name, amount: v.amount, is_taxable: v.is_taxable, note: v.note },
      });
      toast.success(c("saved"));
      setItem(null);
    } catch (e) {
      handleSaveError(itemForm, e);
    }
  }

  async function onRemove() {
    if (!removing) return;
    try {
      await removeItem.mutateAsync(removing.id);
      toast.success(c("deleted"));
    } catch (e) {
      toast.error(describeError(e));
    } finally {
      setRemoving(null);
    }
  }

  function openWaiver() {
    setNote("");
    setWaiving(true);
  }

  const stamp = s.employee_code;

  return (
    <div className="space-y-4">
      <div>
        <Link href="/settlements" className="text-sm text-muted-foreground hover:underline">
          {t("back")}
        </Link>
        <div className="mt-1 flex flex-wrap items-center gap-2">
          <h1 className="text-xl font-semibold">
            {s.employee_name} ({s.employee_code})
          </h1>
          <RunStatusBadge status={s.status} />
        </div>
        <p className="text-xs text-muted-foreground">
          {t("reason")}: {reason} | {t("exitDate")}: {s.exit_date ?? "-"} | {t("finalMonth")}: {s.final_month ? monthLabel(s.final_month) : "-"} |{" "}
          {t("calculatedAt")}: {dateTime(s.calculated_at)}
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        {prepare && editable && (
          <>
            <Button size="sm" variant="outline" onClick={() => setEditingForm(true)}>
              <Pencil className="size-4" />
              {t("editInputs")}
            </Button>
            <Button size="sm" onClick={() => run("calculate")} disabled={act.isPending}>
              <Calculator className="size-4" />
              {s.status === "draft" ? t("calculate") : t("recalculate")}
            </Button>
            <Button size="sm" variant="outline" onClick={() => (s.notice_waived ? run("waive-notice", { waived: false, note: "" }) : openWaiver())} disabled={act.isPending}>
              {s.notice_waived ? t("restoreNotice") : t("waiveNotice")}
            </Button>
          </>
        )}
        {approve && s.status === "calculated" && (
          <Button size="sm" onClick={() => setConfirm("approve")} disabled={act.isPending}>
            <Check className="size-4" />
            {t("approve")}
          </Button>
        )}
        {approve && s.status === "approved" && (
          <Button size="sm" onClick={() => setConfirm("lock")} disabled={act.isPending}>
            <Lock className="size-4" />
            {t("lock")}
          </Button>
        )}
        {prepare && s.status === "approved" && (
          <Button size="sm" variant="outline" onClick={() => setConfirm("reopen")} disabled={act.isPending}>
            <RotateCcw className="size-4" />
            {t("reopen")}
          </Button>
        )}
        {filesOpen && (
          <Button size="sm" variant="outline" disabled={busy !== null} onClick={() => getFile("pdf", `settlements/records/${id}/statement-pdf`, `settlement-${stamp}.pdf`)}>
            <Download className="size-4" />
            {t("statement")}
          </Button>
        )}
        {filesOpen && approve && (
          <Button size="sm" variant="outline" disabled={busy !== null} onClick={() => getFile("bank", `settlements/records/${id}/bank-file`, `settlement-bank-${stamp}.csv`)}>
            <Download className="size-4" />
            {t("bankFile")}
          </Button>
        )}
      </div>
      {!filesOpen && <p className="text-xs text-muted-foreground">{t("filesHint")}</p>}
      {s.notice_waived && (
        <p className="text-sm">
          <Badge variant="secondary">{t("waived")}</Badge> {s.waiver_note}
        </p>
      )}

      {s.warnings.length > 0 && (
        <Card className="border-destructive">
          <CardHeader>
            <CardTitle className="text-destructive">{t("warnings", { count: s.warnings.length })}</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="list-disc space-y-1 pl-5 text-sm">
              {s.warnings.map((w, n) => (
                <li key={n}>{issueText(w)}</li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardContent className="grid gap-3 pt-6 sm:grid-cols-4">
          {[
            [t("gross"), money(s.gross_earnings)],
            [t("deductions"), money(s.total_deductions)],
            [t("netPayable"), money(s.net_payable)],
            [t("taxableTotal"), money(s.taxable_total)],
          ].map(([name, value]) => (
            <div key={name}>
              <p className="text-xs text-muted-foreground">{name}</p>
              <p className="text-lg font-semibold">{value}</p>
            </div>
          ))}
          {recoverable && s.status !== "draft" && (
            <p className="text-sm text-destructive sm:col-span-4">{t("recoverable")}</p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>{t("items.title")}</CardTitle>
          {prepare && editable && (
            <Button size="sm" onClick={() => openItem("new")}>
              <Plus className="size-4" />
              {c("add")}
            </Button>
          )}
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-xs text-muted-foreground">{t("items.hint")}</p>
          {s.items.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("items.none")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("items.kind")}</TableHead>
                  <TableHead>{t("items.name")}</TableHead>
                  <TableHead className="text-right">{t("items.amount")}</TableHead>
                  <TableHead>{t("items.taxable")}</TableHead>
                  {prepare && editable && <TableHead className="w-24 text-right">{c("actions")}</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {s.items.map((x) => (
                  <TableRow key={x.id}>
                    <TableCell>{kindLabel(x.kind)}</TableCell>
                    <TableCell>
                      {x.name}
                      {x.note && <span className="block text-xs text-muted-foreground">{x.note}</span>}
                    </TableCell>
                    <TableCell className="text-right">{money(x.amount)}</TableCell>
                    <TableCell>{x.kind === "earning" ? (x.is_taxable ? c("yes") : c("no")) : "-"}</TableCell>
                    {prepare && editable && (
                      <TableCell className="text-right">
                        <Button variant="ghost" size="sm" aria-label={c("edit")} onClick={() => openItem(x)}>
                          <Pencil className="size-4" />
                        </Button>
                        <Button variant="ghost" size="sm" aria-label={c("delete")} onClick={() => setRemoving(x)}>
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

      <Card>
        <CardHeader>
          <CardTitle>{t("statementTitle")}</CardTitle>
        </CardHeader>
        <CardContent>
          {s.lines.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("noLines")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("items.kind")}</TableHead>
                  <TableHead>{t("items.name")}</TableHead>
                  <TableHead className="text-right">{t("items.amount")}</TableHead>
                  <TableHead className="text-right">{t("taxablePart")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {s.lines.map((l, n) => (
                  <TableRow key={`${l.code}-${n}`}>
                    <TableCell>{kindLabel(l.kind)}</TableCell>
                    <TableCell>
                      {l.name}
                      {l.note && <span className="block text-xs text-muted-foreground">{l.note}</span>}
                    </TableCell>
                    <TableCell className="text-right">{money(l.amount)}</TableCell>
                    <TableCell className="text-right">{l.kind === "earning" ? money(l.taxable_amount) : "-"}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <SettlementFormDialog open={editingForm} onClose={() => setEditingForm(false)} settlement={s} />

      <Dialog open={item !== null} onOpenChange={(o) => !o && setItem(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{item === "new" ? t("items.addTitle") : t("items.editTitle")}</DialogTitle>
          </DialogHeader>
          <form onSubmit={itemForm.handleSubmit(onItem)} className="space-y-4" noValidate>
            <FormField id="si-kind" label={t("items.kind")} error={fieldError(ie.kind, req)}>
              <NativeSelect id="si-kind" disabled={kindChoices.isPending} {...itemForm.register("kind")}>
                <option value="">{kindChoices.isPending ? c("loading") : c("choose")}</option>
                {kinds.map((k) => (
                  <option key={k.value} value={k.value}>
                    {k.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField id="si-name" label={t("items.name")} error={fieldError(ie.name, req)}>
              <Input id="si-name" {...itemForm.register("name")} />
            </FormField>
            <FormField id="si-amount" label={t("items.amount")} error={fieldError(ie.amount, req, t("items.invalidAmount"))}>
              <Input id="si-amount" inputMode="decimal" {...itemForm.register("amount")} />
            </FormField>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" className="size-4" {...itemForm.register("is_taxable")} />
              {t("items.taxableLabel")}
            </label>
            <FormField id="si-note" label={t("items.note")} error={fieldError(ie.note, req)}>
              <Input id="si-note" {...itemForm.register("note")} />
            </FormField>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setItem(null)}>
                {c("cancel")}
              </Button>
              <Button type="submit" disabled={itemForm.formState.isSubmitting}>
                {c("save")}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={removing !== null} onOpenChange={(o) => !o && setRemoving(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("items.deleteTitle")}</DialogTitle>
          </DialogHeader>
          <p className="text-sm">{c("confirmDelete", { name: removing?.name ?? "" })}</p>
          <DialogFooter>
            <Button variant="outline" onClick={() => setRemoving(null)}>
              {c("cancel")}
            </Button>
            <Button variant="destructive" onClick={onRemove} disabled={removeItem.isPending}>
              {c("delete")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={waiving} onOpenChange={(o) => !o && setWaiving(false)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("waiveTitle")}</DialogTitle>
          </DialogHeader>
          <p className="text-sm">{t("waiveText")}</p>
          <Input placeholder={t("waiveReason")} value={note} onChange={(e) => setNote(e.target.value)} />
          <DialogFooter>
            <Button variant="outline" onClick={() => setWaiving(false)}>
              {c("cancel")}
            </Button>
            <Button
              disabled={act.isPending}
              onClick={() => (note.trim() ? run("waive-notice", { waived: true, note }) : toast.error(t("waiveReasonRequired")))}
            >
              {t("waiveNotice")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={confirm !== null} onOpenChange={(o) => !o && setConfirm(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{confirm ? t(`confirm.${confirm}.title`) : ""}</DialogTitle>
          </DialogHeader>
          <p className="text-sm">{confirm ? t(`confirm.${confirm}.text`, { name: s.employee_name }) : ""}</p>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirm(null)}>
              {c("cancel")}
            </Button>
            <Button onClick={() => confirm && run(confirm)} disabled={act.isPending}>
              {confirm ? t(confirm) : ""}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}