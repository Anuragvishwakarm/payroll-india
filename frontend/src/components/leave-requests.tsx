"use client";

import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Check, Plus, X } from "lucide-react";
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
import { useList } from "@/lib/crud";
import { employeeLabel, isExited } from "@/lib/employee-label";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import { toId } from "@/lib/ids";
import type { LeaveRequest, LeaveType } from "@/lib/leave-models";
import { canManage } from "@/lib/roles";
import { useMe } from "@/lib/use-me";
import { useEmployeeNames } from "@/lib/use-employees";

const schema = z.object({
  employee: z.string(),
  leave_type: z.string().min(1),
  from_date: z.string().min(1),
  to_date: z.string().min(1),
  days: z.string().trim().regex(/^\d+(\.[05])?$/),
  reason: z.string().trim(),
});
type Values = z.infer<typeof schema>;
type Action = "approve" | "reject" | "cancel";

const today = () => new Date().toLocaleDateString("en-CA");
const EMPTY = (): Values => ({ employee: "", leave_type: "", from_date: today(), to_date: today(), days: "1", reason: "" });

export function LeaveRequests() {
  const t = useTranslations("attendance.requests");
  const c = useTranslations("common");
  const qc = useQueryClient();
  const { data: me } = useMe();
  const manager = me ? canManage(me.role) : false;
  const isEmployee = me?.role === "employee";
  const { staff, employees, nameOf } = useEmployeeNames();

  const list = useList<LeaveRequest>("attendance/leave-requests");
  const types = useList<LeaveType>("attendance/leave-types");
  const [status, setStatus] = useState("");
  const [applying, setApplying] = useState(false);
  const [decision, setDecision] = useState<{ action: Action; item: LeaveRequest } | null>(null);
  const [note, setNote] = useState("");

  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: EMPTY() });
  const errors = form.formState.errors;
  const req = c("required");

  // Weekly offs and holidays do not count as leave days: ask the server how many working days the dates hold.
  const from = form.watch("from_date");
  const to = form.watch("to_date");
  const who = form.watch("employee");
  const preview = useQuery({
    queryKey: ["attendance/leave-requests", "working-days", from, to, isEmployee ? "me" : who],
    enabled: applying && !!from && !!to && to >= from && from.slice(0, 7) === to.slice(0, 7) && (isEmployee || !!who),
    queryFn: () =>
      api<{ working_days: number; calendar_days: number }>(
        `attendance/leave-requests/working-days?from_date=${from}&to_date=${to}${isEmployee ? "" : `&employee=${who}`}`,
      ),
  });
  const workingCount = preview.data?.working_days;
  useEffect(() => {
    if (workingCount && workingCount > 0) form.setValue("days", String(workingCount));
  }, [workingCount, form]);

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["attendance/leave-requests"] });
    qc.invalidateQueries({ queryKey: ["attendance/leave-balances"] });
  };
  const create = useMutation({
    mutationFn: (data: Record<string, unknown>) =>
      api<LeaveRequest>("attendance/leave-requests", { method: "POST", json: data }),
    onSuccess: refresh,
  });
  const decide = useMutation({
    mutationFn: ({ action, id, note }: { action: Action; id: LeaveRequest["id"]; note: string }) =>
      api<LeaveRequest>(`attendance/leave-requests/${id}/${action}`, { method: "POST", json: { note } }),
    onSuccess: refresh,
  });

  const typeName = (id: unknown) => types.data?.find((x) => String(x.id) === String(id))?.name ?? String(id);
  const activeTypes = (types.data ?? []).filter((x) => x.is_active);
  const rows = (list.data ?? []).filter((r) => !status || r.status === status);

  async function onSubmit(v: Values) {
    if (!isEmployee && !v.employee) {
      form.setError("employee", { message: req });
      return;
    }
    if (v.to_date < v.from_date) {
      form.setError("to_date", { message: t("endBeforeStart") });
      return;
    }
    if (v.from_date.slice(0, 7) !== v.to_date.slice(0, 7)) {
      form.setError("to_date", { message: t("twoMonths") });
      return;
    }
    if (preview.data?.working_days === 0) {
      form.setError("from_date", { message: t("allOff") });
      return;
    }
    const span = preview.data?.working_days ?? (Date.parse(v.to_date) - Date.parse(v.from_date)) / 86400000 + 1;
    if (Number(v.days) <= 0 || Number(v.days) > span) {
      form.setError("days", { message: t("daysRange", { span }) });
      return;
    }
    try {
      await create.mutateAsync({
        leave_type: toId(v.leave_type),
        from_date: v.from_date,
        to_date: v.to_date,
        days: v.days,
        reason: v.reason,
        ...(isEmployee ? {} : { employee: toId(v.employee) }),
      });
      toast.success(t("created"));
      setApplying(false);
    } catch (e) {
      handleSaveError(form, e);
    }
  }

  async function onDecide() {
    if (!decision) return;
    try {
      await decide.mutateAsync({ action: decision.action, id: decision.item.id, note });
      toast.success(t(`done.${decision.action}`));
      setDecision(null);
    } catch (e) {
      toast.error(describeError(e));
    }
  }

  function openDecision(action: Action, item: LeaveRequest) {
    setNote("");
    setDecision({ action, item });
  }

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle>{t("title")}</CardTitle>
          <div className="flex items-center gap-2">
            <NativeSelect aria-label={t("status")} value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">{t("allStatuses")}</option>
              {["pending", "approved", "rejected", "cancelled"].map((s) => (
                <option key={s} value={s}>
                  {t(`statusValues.${s}`)}
                </option>
              ))}
            </NativeSelect>
            <Button
              size="sm"
              onClick={() => {
                form.reset(EMPTY());
                setApplying(true);
              }}
            >
              <Plus className="size-4" />
              {t("apply")}
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          {list.isPending || types.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : list.isError || types.isError ? (
            <p className="text-sm text-destructive">{describeError(list.error ?? types.error)}</p>
          ) : rows.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("noRows")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  {staff && <TableHead>{t("employee")}</TableHead>}
                  <TableHead>{t("type")}</TableHead>
                  <TableHead>{t("from")}</TableHead>
                  <TableHead>{t("to")}</TableHead>
                  <TableHead className="text-right">{t("days")}</TableHead>
                  <TableHead>{t("status")}</TableHead>
                  <TableHead>{t("reason")}</TableHead>
                  <TableHead className="w-28 text-right">{c("actions")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((r) => {
                  const canCancel = (r.status === "pending" && (manager || isEmployee)) || (r.status === "approved" && manager);
                  return (
                    <TableRow key={r.id}>
                      {staff && <TableCell className="font-medium">{nameOf(r.employee)}</TableCell>}
                      <TableCell>{typeName(r.leave_type)}</TableCell>
                      <TableCell>{r.from_date}</TableCell>
                      <TableCell>{r.to_date}</TableCell>
                      <TableCell className="text-right">{r.days}</TableCell>
                      <TableCell>
                        <Badge
                          variant={
                            r.status === "approved" ? "secondary" : r.status === "rejected" ? "destructive" : "outline"
                          }
                        >
                          {t(`statusValues.${r.status}`)}
                        </Badge>
                      </TableCell>
                      <TableCell className="max-w-48 truncate">
                        {r.reason || "-"}
                        {r.decision_note && (
                          <span className="block text-xs text-muted-foreground">{r.decision_note}</span>
                        )}
                      </TableCell>
                      <TableCell className="text-right">
                        {manager && r.status === "pending" && (
                          <>
                            <Button variant="ghost" size="sm" aria-label={t("approve")} onClick={() => openDecision("approve", r)}>
                              <Check className="size-4" />
                            </Button>
                            <Button variant="ghost" size="sm" aria-label={t("reject")} onClick={() => openDecision("reject", r)}>
                              <X className="size-4" />
                            </Button>
                          </>
                        )}
                        {canCancel && (
                          <Button variant="ghost" size="sm" aria-label={t("cancel")} onClick={() => openDecision("cancel", r)}>
                            <Ban className="size-4" />
                          </Button>
                        )}
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Dialog open={applying} onOpenChange={(open) => !open && setApplying(false)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("applyTitle")}</DialogTitle>
          </DialogHeader>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4" noValidate>
            {!isEmployee && (
              <FormField id="lr-employee" label={t("employee")} error={fieldError(errors.employee, req)}>
                <NativeSelect id="lr-employee" {...form.register("employee")}>
                  <option value="">{c("choose")}</option>
                  {employees
                    .filter((e) => !isExited(e))
                    .map((e) => (
                      <option key={e.id} value={String(e.id)}>
                        {employeeLabel(e)}
                      </option>
                    ))}
                </NativeSelect>
              </FormField>
            )}
            <FormField
              id="lr-type"
              label={t("type")}
              hint={activeTypes.length === 0 ? t("noTypes") : undefined}
              error={fieldError(errors.leave_type, req)}
            >
              <NativeSelect id="lr-type" {...form.register("leave_type")}>
                <option value="">{c("choose")}</option>
                {activeTypes.map((x) => (
                  <option key={x.id} value={String(x.id)}>
                    {x.name} ({x.code})
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <div className="grid grid-cols-2 gap-3">
              <FormField id="lr-from" label={t("from")} error={fieldError(errors.from_date, req)}>
                <Input id="lr-from" type="date" {...form.register("from_date")} />
              </FormField>
              <FormField id="lr-to" label={t("to")} error={fieldError(errors.to_date, req)}>
                <Input id="lr-to" type="date" {...form.register("to_date")} />
              </FormField>
            </div>
            <FormField
              id="lr-days"
              label={t("days")}
              hint={
                preview.data
                  ? preview.data.working_days === 0
                    ? t("allOff")
                    : t("workingDays", { count: preview.data.working_days, span: preview.data.calendar_days })
                  : t("daysHint")
              }
              error={fieldError(errors.days, req, t("invalidDays"))}
            >
              <Input id="lr-days" inputMode="decimal" {...form.register("days")} />
            </FormField>
            <FormField id="lr-reason" label={t("reason")} error={fieldError(errors.reason, req)}>
              <Input id="lr-reason" {...form.register("reason")} />
            </FormField>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setApplying(false)}>
                {c("cancel")}
              </Button>
              <Button type="submit" disabled={form.formState.isSubmitting}>
                {t("submit")}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={decision !== null} onOpenChange={(open) => !open && setDecision(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{decision ? t(`decideTitle.${decision.action}`) : ""}</DialogTitle>
          </DialogHeader>
          {decision && (
            <div className="space-y-3">
              <p className="text-sm">
                {t("decideText", {
                  who: staff ? nameOf(decision.item.employee) : typeName(decision.item.leave_type),
                  from: decision.item.from_date,
                  to: decision.item.to_date,
                  days: decision.item.days,
                })}
              </p>
              <Input placeholder={t("notePlaceholder")} value={note} onChange={(e) => setNote(e.target.value)} />
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setDecision(null)}>
              {c("cancel")}
            </Button>
            <Button onClick={onDecide} disabled={decide.isPending}>
              {decision ? t(decision.action) : ""}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}