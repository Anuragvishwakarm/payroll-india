"use client";

import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { FormField } from "@/components/form-field";
import { NativeSelect } from "@/components/native-select";
import { useChoices } from "@/lib/choices";
import { useList, useSave } from "@/lib/crud";
import { employeeLabel } from "@/lib/employee-label";
import { fieldError, handleSaveError } from "@/lib/form";
import { toId } from "@/lib/ids";
import type { Settlement } from "@/lib/settlement-types";
import { useEmployeeNames } from "@/lib/use-employees";

const days = z.string().trim().regex(/^\d+(\.\d)?$/);
const optDays = z.string().trim().regex(/^(\d+(\.\d)?)?$/);
const optMoney = z.string().trim().regex(/^(\d+(\.\d{1,2})?)?$/);
const schema = z.object({
  employee: z.string(),
  exit_reason: z.string().min(1),
  notice_days_required: days,
  notice_days_served: days,
  leave_days_cap: optDays,
  leave_days_override: optDays,
  gratuity_override: optMoney,
  bonus_override: optMoney,
});
type Values = z.infer<typeof schema>;
const EMPTY: Values = {
  employee: "",
  exit_reason: "",
  notice_days_required: "0",
  notice_days_served: "0",
  leave_days_cap: "",
  leave_days_override: "",
  gratuity_override: "",
  bonus_override: "",
};

export function SettlementFormDialog({
  open,
  onClose,
  settlement,
  onSaved,
}: {
  open: boolean;
  onClose: () => void;
  settlement?: Settlement;
  onSaved?: (s: Settlement) => void;
}) {
  const t = useTranslations("settlements.form");
  const c = useTranslations("common");
  const { employees } = useEmployeeNames();
  const existing = useList<Settlement>("settlements/records");
  const choices = useChoices("settlements/records", open);
  const reasons = choices.data?.exit_reason ?? [];
  const save = useSave<Settlement>("settlements/records");

  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: EMPTY });
  const errors = form.formState.errors;
  const req = c("required");
  const isNew = !settlement;

  useEffect(() => {
    if (!open) return;
    form.reset(
      settlement
        ? {
            employee: String(settlement.employee),
            exit_reason: settlement.exit_reason,
            notice_days_required: settlement.notice_days_required,
            notice_days_served: settlement.notice_days_served,
            leave_days_cap: settlement.leave_days_cap ?? "",
            leave_days_override: settlement.leave_days_override ?? "",
            gratuity_override: settlement.gratuity_override ?? "",
            bonus_override: settlement.bonus_override ?? "",
          }
        : EMPTY,
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, settlement?.id]);

  const taken = new Set((existing.data ?? []).map((s) => String(s.employee)));

  async function onSubmit(v: Values) {
    if (isNew && !v.employee) return form.setError("employee", { message: req });
    const data: Record<string, unknown> = {
      exit_reason: v.exit_reason,
      notice_days_required: v.notice_days_required,
      notice_days_served: v.notice_days_served,
      leave_days_cap: v.leave_days_cap || null,
      leave_days_override: v.leave_days_override || null,
      gratuity_override: v.gratuity_override || null,
      bonus_override: v.bonus_override || null,
    };
    if (isNew) data.employee = toId(v.employee);
    try {
      const saved = await save.mutateAsync({ id: settlement?.id, data });
      toast.success(c("saved"));
      onSaved?.(saved);
      onClose();
    } catch (e) {
      handleSaveError(form, e);
    }
  }

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{isNew ? t("addTitle") : t("editTitle")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4" noValidate>
          {isNew && (
            <FormField id="st-employee" label={t("employee")} hint={t("employeeHint")} error={fieldError(errors.employee, req)}>
              <NativeSelect id="st-employee" {...form.register("employee")}>
                <option value="">{c("choose")}</option>
                {employees
                  .filter((e) => !taken.has(String(e.id)))
                  .map((e) => (
                    <option key={e.id} value={String(e.id)}>
                      {employeeLabel(e)}
                    </option>
                  ))}
              </NativeSelect>
            </FormField>
          )}
          <FormField id="st-reason" label={t("reason")} error={fieldError(errors.exit_reason, req)}>
            <NativeSelect id="st-reason" disabled={choices.isPending} {...form.register("exit_reason")}>
              <option value="">{choices.isPending ? c("loading") : c("choose")}</option>
              {reasons.map((r) => (
                <option key={r.value} value={r.value}>
                  {r.label}
                </option>
              ))}
            </NativeSelect>
          </FormField>
          <div className="grid grid-cols-2 gap-3">
            <FormField id="st-required" label={t("noticeRequired")} error={fieldError(errors.notice_days_required, req, t("invalidDays"))}>
              <Input id="st-required" inputMode="decimal" {...form.register("notice_days_required")} />
            </FormField>
            <FormField id="st-served" label={t("noticeServed")} error={fieldError(errors.notice_days_served, req, t("invalidDays"))}>
              <Input id="st-served" inputMode="decimal" {...form.register("notice_days_served")} />
            </FormField>
          </div>
          <FormField id="st-cap" label={t("leaveCap")} hint={t("optional")} error={fieldError(errors.leave_days_cap, req, t("invalidDays"))}>
            <Input id="st-cap" inputMode="decimal" {...form.register("leave_days_cap")} />
          </FormField>
          <FormField id="st-override" label={t("leaveOverride")} hint={t("optional")} error={fieldError(errors.leave_days_override, req, t("invalidDays"))}>
            <Input id="st-override" inputMode="decimal" {...form.register("leave_days_override")} />
          </FormField>
          <FormField id="st-gratuity" label={t("gratuityOverride")} hint={t("optional")} error={fieldError(errors.gratuity_override, req, t("invalidAmount"))}>
            <Input id="st-gratuity" inputMode="decimal" {...form.register("gratuity_override")} />
          </FormField>
          <FormField id="st-bonus" label={t("bonusOverride")} hint={t("bonusHint")} error={fieldError(errors.bonus_override, req, t("invalidAmount"))}>
            <Input id="st-bonus" inputMode="decimal" {...form.register("bonus_override")} />
          </FormField>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {c("cancel")}
            </Button>
            <Button type="submit" disabled={form.formState.isSubmitting}>
              {c("save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
