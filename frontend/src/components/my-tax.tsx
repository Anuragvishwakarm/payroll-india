"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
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
import { api } from "@/lib/api";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import { money } from "@/lib/money";
import { monthLabel } from "@/lib/month";
import { MONEY_RE, type DeductionCategory, type MyDeclaration, type TaxSummary } from "@/lib/tax";

const schema = z.object({
  category: z.string(),
  declared_amount: z.string().trim().regex(MONEY_RE),
  remarks: z.string().trim(),
});
type Values = z.infer<typeof schema>;

type Cat = DeductionCategory & { name?: string };

export function MyTax() {
  const t = useTranslations("tax.my");
  const ta = useTranslations("tax");
  const c = useTranslations("common");
  const qc = useQueryClient();

  const summary = useQuery({ queryKey: ["me/tax-summary"], queryFn: () => api<TaxSummary>("me/tax-summary") });
  const cats = useQuery({ queryKey: ["me/deduction-categories"], queryFn: () => api<Cat[]>("me/deduction-categories") });
  const year = summary.data?.tax_year;
  const decls = useQuery({
    queryKey: ["me/declarations", year],
    enabled: year !== undefined,
    queryFn: () => api<MyDeclaration[]>(`me/declarations?tax_year=${year}`),
  });

  const [editing, setEditing] = useState<MyDeclaration | "new" | null>(null);
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { category: "", declared_amount: "", remarks: "" } });
  const errors = form.formState.errors;
  const req = c("required");

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["me/declarations"] });
    qc.invalidateQueries({ queryKey: ["me/tax-summary"] });
  };
  const saveDecl = useMutation({
    mutationFn: ({ id, data }: { id?: MyDeclaration["id"]; data: Record<string, unknown> }) =>
      id === undefined
        ? api<MyDeclaration>("me/declarations", { method: "POST", json: data })
        : api<MyDeclaration>(`me/declarations/${id}`, { method: "PATCH", json: data }),
    onSuccess: refresh,
  });
  const setRegime = useMutation({
    mutationFn: (regime: string) => api("me/regime", { method: "POST", json: { tax_year: year, regime } }),
    onSuccess: refresh,
  });

  if (summary.isPending || cats.isPending) return <Skeleton className="h-64 w-full" />;
  if (summary.isError || cats.isError) return <p className="text-sm text-destructive">{describeError(summary.error ?? cats.error)}</p>;

  const s = summary.data;
  const categories = cats.data;
  const rows = decls.data ?? [];
  const used = new Set(rows.map((d) => d.category));
  const counted = new Map(s.declarations.map((d) => [d.category, d.counted_now]));
  const limitOf = (code: string) => categories.find((x) => x.code === code)?.annual_limit ?? null;
  const nameOf = (code: string) => categories.find((x) => x.code === code)?.name ?? "";

  function openForm(item: MyDeclaration | "new") {
    form.reset(item === "new" ? { category: "", declared_amount: "", remarks: "" } : { category: item.category, declared_amount: item.declared_amount, remarks: item.remarks });
    setEditing(item);
  }

  async function onSubmit(v: Values) {
    const isNew = editing === "new";
    if (isNew && !v.category) return form.setError("category", { message: req });
    try {
      await saveDecl.mutateAsync({
        id: editing !== null && editing !== "new" ? editing.id : undefined,
        data: isNew ? { tax_year: s.tax_year, category: v.category, declared_amount: v.declared_amount, remarks: v.remarks } : { declared_amount: v.declared_amount, remarks: v.remarks },
      });
      toast.success(c("saved"));
      setEditing(null);
    } catch (e) {
      handleSaveError(form, e);
    }
  }

  async function onRegime(regime: string) {
    try {
      await setRegime.mutateAsync(regime);
      toast.success(t("regimeSaved"));
    } catch (e) {
      toast.error(describeError(e));
    }
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">{t("year", { year: s.tax_year, next: s.tax_year + 1 })}</p>

      <Card>
        <CardHeader>
          <CardTitle>{t("regimeTitle")}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          <p className="text-sm">
            {t("regimeNow")}: <span className="font-medium">{t(`regime.${s.regime.regime}`)}</span>{" "}
            {s.regime.is_default && <Badge variant="outline">{t("default")}</Badge>}
          </p>
          {s.regime.can_change ? (
            <div className="flex items-center gap-2">
              {(["new", "old"] as const)
                .filter((r) => r !== s.regime.regime)
                .map((r) => (
                  <Button key={r} size="sm" variant="outline" disabled={setRegime.isPending} onClick={() => onRegime(r)}>
                    {t("switchTo", { regime: t(`regime.${r}`) })}
                  </Button>
                ))}
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">{t("regimeLocked")}</p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>{t("summaryTitle")}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-4">
            {[
              [t("declaredTotal"), money(s.declared_total)],
              [t("verifiedTotal"), money(s.verified_total)],
              [t("tdsSoFar"), money(s.tds_deducted_so_far)],
              [t("projectedTax"), s.projected ? money(s.projected.annual_tax) : "-"],
            ].map(([name, value]) => (
              <div key={name}>
                <p className="text-xs text-muted-foreground">{name}</p>
                <p className="text-lg font-semibold">{value}</p>
              </div>
            ))}
          </div>
          <p className="text-xs text-muted-foreground">{s.proof_cutoff_reached ? t("cutoffReached") : t("cutoffNotReached")}</p>
          {s.opening && (
            <p className="text-xs text-muted-foreground">
              {t("opening", { income: money(s.opening.taxable_income), tds: money(s.opening.tds_deducted) })}
            </p>
          )}
          {s.months.length > 0 && (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("month")}</TableHead>
                  <TableHead className="text-right">{t("taxableMonth")}</TableHead>
                  <TableHead className="text-right">{t("tds")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {s.months.map((m) => (
                  <TableRow key={m.month}>
                    <TableCell>{monthLabel(m.month)}</TableCell>
                    <TableCell className="text-right">{money(m.taxable_income_month)}</TableCell>
                    <TableCell className="text-right">{money(m.tds_amount)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>{t("declarationsTitle")}</CardTitle>
          <Button size="sm" onClick={() => openForm("new")}>
            <Plus className="size-4" />
            {c("add")}
          </Button>
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-xs text-muted-foreground">{t("declarationsHint")}</p>
          {decls.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : decls.isError ? (
            <p className="text-sm text-destructive">{describeError(decls.error)}</p>
          ) : rows.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("none")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("category")}</TableHead>
                  <TableHead className="text-right">{t("declared")}</TableHead>
                  <TableHead className="text-right">{t("verified")}</TableHead>
                  <TableHead className="text-right">{t("counted")}</TableHead>
                  <TableHead>{ta("statusLabel")}</TableHead>
                  <TableHead className="w-16 text-right">{c("actions")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((d) => (
                  <TableRow key={d.id}>
                    <TableCell className="font-medium">
                      {d.category}
                      {nameOf(d.category) && <span className="block text-xs text-muted-foreground">{nameOf(d.category)}</span>}
                      {limitOf(d.category) && <span className="block text-xs text-muted-foreground">{t("limit", { amount: money(limitOf(d.category)) })}</span>}
                    </TableCell>
                    <TableCell className="text-right">{money(d.declared_amount)}</TableCell>
                    <TableCell className="text-right">{money(d.verified_amount)}</TableCell>
                    <TableCell className="text-right">{money(counted.get(d.category))}</TableCell>
                    <TableCell>
                      <Badge variant={d.status === "verified" ? "secondary" : d.status === "rejected" ? "destructive" : "outline"}>
                        {ta(`statusValues.${d.status}`)}
                      </Badge>
                      {d.verifier_note && <span className="block text-xs text-muted-foreground">{d.verifier_note}</span>}
                    </TableCell>
                    <TableCell className="text-right">
                      {d.status !== "verified" && (
                        <Button variant="ghost" size="sm" aria-label={c("edit")} onClick={() => openForm(d)}>
                          <Pencil className="size-4" />
                        </Button>
                      )}
                    </TableCell>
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
            <FormField id="md-category" label={t("category")} error={fieldError(errors.category, req)}>
              <NativeSelect id="md-category" disabled={editing !== "new"} {...form.register("category")}>
                <option value="">{c("choose")}</option>
                {categories
                  .filter((x) => editing !== "new" || !used.has(x.code))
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
            <FormField id="md-amount" label={t("declared")} error={fieldError(errors.declared_amount, req, t("invalidAmount"))}>
              <Input id="md-amount" inputMode="decimal" {...form.register("declared_amount")} />
            </FormField>
            <FormField id="md-remarks" label={t("remarks")} error={fieldError(errors.remarks, req)}>
              <Input id="md-remarks" {...form.register("remarks")} />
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
    </div>
  );
}