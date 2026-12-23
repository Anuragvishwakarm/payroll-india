"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { KeyRound, Pencil, Plus, Power } from "lucide-react";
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
import { useList, useSave } from "@/lib/crud";
import { isExited } from "@/lib/employee-label";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import { toId } from "@/lib/ids";
import { dateTime } from "@/lib/month";
import { USER_ROLES, type UserRec } from "@/lib/user-types";
import { useEmployeeNames } from "@/lib/use-employees";
import { useMe } from "@/lib/use-me";

const schema = z.object({
  username: z.string().trim().regex(/^[\w.@+-]*$/),
  first_name: z.string().trim(),
  last_name: z.string().trim(),
  email: z.string().trim().regex(/^([^\s@]+@[^\s@]+\.[^\s@]+)?$/),
  role: z.string().min(1),
  password: z.string(),
  employee: z.string(),
});
type Values = z.infer<typeof schema>;
const EMPTY: Values = { username: "", first_name: "", last_name: "", email: "", role: "", password: "", employee: "" };

const pwSchema = z.object({ password: z.string(), confirm: z.string() });
type PwValues = z.infer<typeof pwSchema>;

function fullName(u: UserRec) {
  return `${u.first_name} ${u.last_name}`.trim() || "-";
}

export function UsersPage() {
  const t = useTranslations("users");
  const { data: me } = useMe();
  if (!me) return <Skeleton className="h-40 w-full" />;
  if (me.role !== "company_admin") return <p className="text-sm text-muted-foreground">{t("adminOnly")}</p>;
  return <UsersAdmin />;
}

function UsersAdmin() {
  const t = useTranslations("users");
  const r = useTranslations("roles");
  const c = useTranslations("common");
  const list = useList<UserRec>("users");
  const save = useSave<UserRec>("users");
  const { employees } = useEmployeeNames();

  const [editing, setEditing] = useState<UserRec | "new" | null>(null);
  const [pwUser, setPwUser] = useState<UserRec | null>(null);
  const [toggling, setToggling] = useState<UserRec | null>(null);

  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: EMPTY });
  const errors = form.formState.errors;
  const pwForm = useForm<PwValues>({ resolver: zodResolver(pwSchema), defaultValues: { password: "", confirm: "" } });
  const pwErrors = pwForm.formState.errors;
  const req = c("required");
  const isNew = editing === "new";

  const linkable = employees.filter((e) => {
    const owner = (e as unknown as { user?: number | string | null }).user ?? null;
    const mine = editing !== null && editing !== "new" && owner !== null && String(owner) === String(editing.id);
    return mine || (owner === null && !isExited(e));
  });

  function openForm(u: UserRec | "new") {
    form.reset(
      u === "new"
        ? EMPTY
        : {
            username: u.username,
            first_name: u.first_name,
            last_name: u.last_name,
            email: u.email,
            role: u.role,
            password: "",
            employee: u.employee ? String(u.employee.id) : "",
          },
    );
    setEditing(u);
  }

  async function onSubmit(v: Values) {
    if (isNew) {
      if (v.username.length < 3) return form.setError("username", { message: t("usernameShort") });
      if (v.password.length < 8) return form.setError("password", { message: t("passwordShort") });
    }
    const data: Record<string, unknown> = {
      first_name: v.first_name,
      last_name: v.last_name,
      email: v.email,
      role: v.role,
      employee: v.employee ? toId(v.employee) : null,
    };
    if (isNew) {
      data.username = v.username;
      data.password = v.password;
      if (!v.employee) delete data.employee;
    }
    try {
      await save.mutateAsync({ id: editing !== null && editing !== "new" ? editing.id : undefined, data });
      toast.success(c("saved"));
      setEditing(null);
    } catch (e) {
      handleSaveError(form, e);
    }
  }

  function openPassword(u: UserRec) {
    pwForm.reset({ password: "", confirm: "" });
    setPwUser(u);
  }

  async function onPassword(v: PwValues) {
    if (!pwUser) return;
    if (v.password.length < 8) return pwForm.setError("password", { message: t("passwordShort") });
    if (v.password !== v.confirm) return pwForm.setError("confirm", { message: t("passwordMismatch") });
    try {
      await api(`users/${pwUser.id}/set-password`, { method: "POST", json: { password: v.password } });
      toast.success(t("passwordSaved"));
      setPwUser(null);
    } catch (e) {
      handleSaveError(pwForm, e);
    }
  }

  async function onToggle() {
    if (!toggling) return;
    const next = !toggling.is_active;
    try {
      await save.mutateAsync({ id: toggling.id, data: { is_active: next } });
      toast.success(next ? t("done.activate") : t("done.deactivate"));
    } catch (e) {
      toast.error(describeError(e));
    } finally {
      setToggling(null);
    }
  }

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>{t("title")}</CardTitle>
          <Button size="sm" onClick={() => openForm("new")}>
            <Plus className="size-4" />
            {t("add")}
          </Button>
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-xs text-muted-foreground">{t("hint")}</p>
          {list.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : list.isError ? (
            <p className="text-sm text-destructive">{describeError(list.error)}</p>
          ) : list.data.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("none")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("username")}</TableHead>
                  <TableHead>{t("name")}</TableHead>
                  <TableHead>{t("role")}</TableHead>
                  <TableHead>{t("employee")}</TableHead>
                  <TableHead>{t("lastLogin")}</TableHead>
                  <TableHead>{t("statusLabel")}</TableHead>
                  <TableHead className="w-36 text-right">{c("actions")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {list.data.map((u) => (
                  <TableRow key={u.id}>
                    <TableCell className="font-medium">
                      {u.username} {u.is_self && <Badge variant="outline">{t("you")}</Badge>}
                    </TableCell>
                    <TableCell>
                      {fullName(u)}
                      {u.email && <span className="block text-xs text-muted-foreground">{u.email}</span>}
                    </TableCell>
                    <TableCell>
                      <Badge variant="secondary">{r(u.role)}</Badge>
                    </TableCell>
                    <TableCell>{u.employee ? `${u.employee.full_name} (${u.employee.employee_code})` : "-"}</TableCell>
                    <TableCell>{u.last_login ? dateTime(u.last_login) : t("never")}</TableCell>
                    <TableCell>
                      <Badge variant={u.is_active ? "secondary" : "destructive"}>{u.is_active ? t("active") : t("inactive")}</Badge>
                    </TableCell>
                    <TableCell className="text-right">
                      <Button variant="ghost" size="sm" aria-label={c("edit")} onClick={() => openForm(u)}>
                        <Pencil className="size-4" />
                      </Button>
                      <Button variant="ghost" size="sm" aria-label={t("resetPassword")} onClick={() => openPassword(u)}>
                        <KeyRound className="size-4" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        disabled={u.is_self}
                        aria-label={u.is_active ? t("deactivate") : t("activate")}
                        onClick={() => setToggling(u)}
                      >
                        <Power className="size-4" />
                      </Button>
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
            <DialogTitle>{isNew ? t("addTitle") : t("editTitle")}</DialogTitle>
          </DialogHeader>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4" noValidate>
            <FormField id="u-username" label={t("username")} error={fieldError(errors.username, req, t("invalidUsername"))}>
              <Input id="u-username" autoComplete="off" readOnly={!isNew} {...form.register("username")} />
            </FormField>
            <div className="grid grid-cols-2 gap-3">
              <FormField id="u-first" label={t("firstName")} error={fieldError(errors.first_name, req)}>
                <Input id="u-first" {...form.register("first_name")} />
              </FormField>
              <FormField id="u-last" label={t("lastName")} error={fieldError(errors.last_name, req)}>
                <Input id="u-last" {...form.register("last_name")} />
              </FormField>
            </div>
            <FormField id="u-email" label={t("email")} error={fieldError(errors.email, req, t("invalidEmail"))}>
              <Input id="u-email" type="email" {...form.register("email")} />
            </FormField>
            <FormField id="u-role" label={t("role")} error={fieldError(errors.role, req)}>
              <NativeSelect id="u-role" {...form.register("role")}>
                <option value="">{c("choose")}</option>
                {USER_ROLES.map((x) => (
                  <option key={x} value={x}>
                    {r(x)}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            {isNew && (
              <FormField id="u-password" label={t("password")} hint={t("passwordHint")} error={fieldError(errors.password, req)}>
                <Input id="u-password" type="password" autoComplete="new-password" {...form.register("password")} />
              </FormField>
            )}
            <FormField id="u-employee" label={t("employee")} hint={t("employeeHint")} error={fieldError(errors.employee, req)}>
              <NativeSelect id="u-employee" {...form.register("employee")}>
                <option value="">{t("noEmployee")}</option>
                {linkable.map((e) => (
                  <option key={e.id} value={String(e.id)}>
                    {(e as unknown as { employee_code?: string; first_name?: string; last_name?: string }).employee_code}{" "}
                    {`${(e as unknown as { first_name?: string }).first_name ?? ""} ${(e as unknown as { last_name?: string }).last_name ?? ""}`.trim()}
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

      <Dialog open={pwUser !== null} onOpenChange={(o) => !o && setPwUser(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("passwordTitle", { name: pwUser?.username ?? "" })}</DialogTitle>
          </DialogHeader>
          <form onSubmit={pwForm.handleSubmit(onPassword)} className="space-y-4" noValidate>
            <FormField id="pw-new" label={t("password")} hint={t("passwordHint")} error={fieldError(pwErrors.password, req)}>
              <Input id="pw-new" type="password" autoComplete="new-password" {...pwForm.register("password")} />
            </FormField>
            <FormField id="pw-confirm" label={t("confirmPassword")} error={fieldError(pwErrors.confirm, req)}>
              <Input id="pw-confirm" type="password" autoComplete="new-password" {...pwForm.register("confirm")} />
            </FormField>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setPwUser(null)}>
                {c("cancel")}
              </Button>
              <Button type="submit" disabled={pwForm.formState.isSubmitting}>
                {t("resetPassword")}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={toggling !== null} onOpenChange={(o) => !o && setToggling(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{toggling?.is_active ? t("confirm.deactivate.title") : t("confirm.activate.title")}</DialogTitle>
          </DialogHeader>
          <p className="text-sm">
            {toggling?.is_active
              ? t("confirm.deactivate.text", { name: toggling?.username ?? "" })
              : t("confirm.activate.text", { name: toggling?.username ?? "" })}
          </p>
          <DialogFooter>
            <Button variant="outline" onClick={() => setToggling(null)}>
              {c("cancel")}
            </Button>
            <Button variant={toggling?.is_active ? "destructive" : "default"} onClick={onToggle} disabled={save.isPending}>
              {toggling?.is_active ? t("deactivate") : t("activate")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}