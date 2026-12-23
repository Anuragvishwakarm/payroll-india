"use client";

import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { FormField } from "@/components/form-field";
import { NativeSelect } from "@/components/native-select";
import { api } from "@/lib/api";
import { useChoices } from "@/lib/choices";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import type { Company } from "@/lib/models";
import { canManage } from "@/lib/roles";
import { useMe } from "@/lib/use-me";

const schema = z.object({
  name: z.string().trim().min(1),
  legal_name: z.string().trim().min(1),
  pan: z.string().trim(),
  tan: z.string().trim(),
  pf_code: z.string().trim(),
  esi_code: z.string().trim(),
  state: z.string().min(1),
  address: z.string().trim(),
  overtime_multiplier: z
    .string()
    .trim()
    .regex(/^\d(\.\d{1,2})?$/)
    .refine((v) => Number(v) >= 1 && Number(v) <= 5),
  // loan policy: empty = no limit; ranges are checked in onSubmit so the messages are translated
  loan_max_amount: z.string().trim().regex(/^(\d{1,10}(\.\d{1,2})?)?$/),
  advance_max_amount: z.string().trim().regex(/^(\d{1,10}(\.\d{1,2})?)?$/),
  loan_max_emi_percent: z.string().trim().regex(/^(\d{1,3}(\.\d{1,2})?)?$/),
  loan_one_at_a_time: z.boolean(),
  notify_payslip: z.boolean(),
  notify_leave: z.boolean(),
  notify_approval: z.boolean(),
});
type Values = z.infer<typeof schema>;

function toValues(c: Company): Values {
  return {
    name: c.name,
    legal_name: c.legal_name,
    pan: c.pan,
    tan: c.tan,
    pf_code: c.pf_code,
    esi_code: c.esi_code,
    state: c.state,
    address: c.address,
    overtime_multiplier: c.overtime_multiplier,
    loan_max_amount: c.loan_max_amount ?? "",
    advance_max_amount: c.advance_max_amount ?? "",
    loan_max_emi_percent: c.loan_max_emi_percent ?? "",
    loan_one_at_a_time: c.loan_one_at_a_time,
    notify_payslip: c.notify_payslip,
    notify_leave: c.notify_leave,
    notify_approval: c.notify_approval,
  };
}

export function CompanyTab() {
  const q = useQuery({ queryKey: ["company"], queryFn: () => api<Company>("company") });
  if (q.isPending) return <Skeleton className="h-64 w-full" />;
  if (q.isError) return <p className="text-sm text-destructive">{describeError(q.error)}</p>;
  return <CompanyForm company={q.data} />;
}

function CompanyForm({ company }: { company: Company }) {
  const t = useTranslations("org.company");
  const c = useTranslations("common");
  const qc = useQueryClient();
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;
  const choices = useChoices("company", writable);
  const states = choices.data?.state ?? [];

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: toValues(company),
  });
  const errors = form.formState.errors;

  const save = useMutation({
    mutationFn: (data: Record<string, unknown>) => api<Company>("company", { method: "PATCH", json: data }),
    onSuccess: (saved) => {
      qc.setQueryData(["company"], saved);
      qc.invalidateQueries({ queryKey: ["me"] }); // header shows the company name
    },
  });

  async function onSubmit(values: Values) {
    let bad = false;
    for (const name of ["loan_max_amount", "advance_max_amount"] as const) {
      if (values[name] !== "" && Number(values[name]) < 0.01) {
        form.setError(name, { message: t("invalidLoanAmount") });
        bad = true;
      }
    }
    const percent = values.loan_max_emi_percent;
    if (percent !== "" && (Number(percent) < 1 || Number(percent) > 100)) {
      form.setError("loan_max_emi_percent", { message: t("invalidEmiPercent") });
      bad = true;
    }
    if (bad) return;
    try {
      const toNull = (v: string) => (v === "" ? null : v);
      const saved = await save.mutateAsync({
        ...values,
        loan_max_amount: toNull(values.loan_max_amount),
        advance_max_amount: toNull(values.advance_max_amount),
        loan_max_emi_percent: toNull(values.loan_max_emi_percent),
      });
      form.reset(toValues(saved));
      toast.success(c("saved"));
    } catch (e) {
      handleSaveError(form, e);
    }
  }

  const req = c("required");

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
      </CardHeader>
      <CardContent>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="space-y-4">
          <fieldset disabled={!writable} className="min-w-0 space-y-4 border-0 p-0">
            <div className="grid gap-4 sm:grid-cols-2">
              <FormField id="c-name" label={t("name")} error={fieldError(errors.name, req)}>
                <Input id="c-name" {...form.register("name")} />
              </FormField>
              <FormField id="c-legal" label={t("legalName")} error={fieldError(errors.legal_name, req)}>
                <Input id="c-legal" {...form.register("legal_name")} />
              </FormField>
              <FormField id="c-pan" label={t("pan")} hint={t("panHint")} error={fieldError(errors.pan, req)}>
                <Input
                  id="c-pan"
                  className="uppercase"
                  {...form.register("pan", { setValueAs: (v: string) => v.trim().toUpperCase() })}
                />
              </FormField>
              <FormField id="c-tan" label={t("tan")} hint={t("tanHint")} error={fieldError(errors.tan, req)}>
                <Input
                  id="c-tan"
                  className="uppercase"
                  {...form.register("tan", { setValueAs: (v: string) => v.trim().toUpperCase() })}
                />
              </FormField>
              <FormField id="c-pf" label={t("pfCode")} error={fieldError(errors.pf_code, req)}>
                <Input id="c-pf" {...form.register("pf_code")} />
              </FormField>
              <FormField id="c-esi" label={t("esiCode")} error={fieldError(errors.esi_code, req)}>
                <Input id="c-esi" {...form.register("esi_code")} />
              </FormField>
              <FormField id="c-state" label={t("state")} error={fieldError(errors.state, req)}>
                <NativeSelect id="c-state" {...form.register("state")}>
                  {/* Readers (no OPTIONS data) still see the saved value. */}
                  {states.length === 0 && <option value={company.state}>{company.state}</option>}
                  {states.map((s) => (
                    <option key={s.value} value={s.value}>
                      {s.label}
                    </option>
                  ))}
                </NativeSelect>
              </FormField>
            </div>
            <FormField
              id="c-ot"
              label={t("overtimeMultiplier")}
              hint={t("overtimeHint")}
              error={fieldError(errors.overtime_multiplier, req, t("invalidMultiplier"))}
            >
              <Input id="c-ot" inputMode="decimal" className="max-w-40" {...form.register("overtime_multiplier")} />
            </FormField>
            <div className="space-y-3 rounded-md border p-4">
              <div>
                <p className="text-sm font-medium">{t("loanPolicy")}</p>
                <p className="text-xs text-muted-foreground">{t("loanPolicyHint")}</p>
              </div>
              <div className="grid gap-4 sm:grid-cols-3">
                <FormField
                  id="c-loan-max"
                  label={t("loanMax")}
                  error={fieldError(errors.loan_max_amount, req, t("invalidLoanAmount"))}
                >
                  <Input id="c-loan-max" inputMode="decimal" {...form.register("loan_max_amount")} />
                </FormField>
                <FormField
                  id="c-advance-max"
                  label={t("advanceMax")}
                  error={fieldError(errors.advance_max_amount, req, t("invalidLoanAmount"))}
                >
                  <Input id="c-advance-max" inputMode="decimal" {...form.register("advance_max_amount")} />
                </FormField>
                <FormField
                  id="c-emi-percent"
                  label={t("emiPercent")}
                  hint={t("emiPercentHint")}
                  error={fieldError(errors.loan_max_emi_percent, req, t("invalidEmiPercent"))}
                >
                  <Input id="c-emi-percent" inputMode="decimal" {...form.register("loan_max_emi_percent")} />
                </FormField>
              </div>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" className="size-4" {...form.register("loan_one_at_a_time")} />
                {t("oneOpenLoan")}
              </label>
            </div>
            <div className="space-y-3 rounded-md border p-4">
              <div>
                <p className="text-sm font-medium">{t("notifyTitle")}</p>
                <p className="text-xs text-muted-foreground">{t("notifyHint")}</p>
              </div>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" className="size-4" {...form.register("notify_payslip")} />
                {t("notifyPayslip")}
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" className="size-4" {...form.register("notify_leave")} />
                {t("notifyLeave")}
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" className="size-4" {...form.register("notify_approval")} />
                {t("notifyApproval")}
              </label>
            </div>
            <FormField id="c-address" label={t("address")} error={fieldError(errors.address, req)}>
              <Textarea id="c-address" rows={3} {...form.register("address")} />
            </FormField>
          </fieldset>
          {writable && (
            <Button type="submit" disabled={form.formState.isSubmitting}>
              {c("save")}
            </Button>
          )}
        </form>
      </CardContent>
    </Card>
  );
}
