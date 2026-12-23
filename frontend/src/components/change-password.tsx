"use client";

import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { FormField } from "@/components/form-field";
import { appLanguage } from "@/lib/language";

const schema = z.object({ current_password: z.string(), new_password: z.string(), confirm: z.string() });
type Values = z.infer<typeof schema>;
const EMPTY: Values = { current_password: "", new_password: "", confirm: "" };

export function ChangePassword() {
  const t = useTranslations("account");
  const c = useTranslations("common");
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: EMPTY });
  const errors = form.formState.errors;

  async function onSubmit(v: Values) {
    if (!v.current_password) return form.setError("current_password", { message: c("required") });
    if (v.new_password.length < 8) return form.setError("new_password", { message: t("short") });
    if (v.new_password !== v.confirm) return form.setError("confirm", { message: t("mismatch") });
    try {
      // Through our own Next route: it keeps this browser signed in while every other device is signed out.
      const res = await fetch("/api/auth/password", {
        method: "POST",
        headers: { "content-type": "application/json", "x-app-language": appLanguage() },
        body: JSON.stringify({ current_password: v.current_password, new_password: v.new_password }),
        cache: "no-store",
      });
      if (res.ok) {
        toast.success(t("savedOthers"));
        form.reset(EMPTY);
        return;
      }
      const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
      let shown = false;
      for (const field of ["current_password", "new_password"] as const) {
        const messages = data[field];
        if (Array.isArray(messages) && typeof messages[0] === "string") {
          form.setError(field, { message: messages[0] });
          shown = true;
        }
      }
      if (!shown) {
        toast.error(res.status === 429 ? t("tooMany") : res.status === 401 ? t("sessionExpired") : t("failed"));
      }
    } catch {
      toast.error(t("failed"));
    }
  }

  return (
    <Card className="max-w-md">
      <CardHeader>
        <CardTitle>{t("changeTitle")}</CardTitle>
      </CardHeader>
      <CardContent>
        <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4" noValidate>
          <FormField id="cp-current" label={t("currentPassword")} error={errors.current_password?.message}>
            <Input id="cp-current" type="password" autoComplete="current-password" {...form.register("current_password")} />
          </FormField>
          <FormField id="cp-new" label={t("newPassword")} hint={t("hint")} error={errors.new_password?.message}>
            <Input id="cp-new" type="password" autoComplete="new-password" {...form.register("new_password")} />
          </FormField>
          <FormField id="cp-confirm" label={t("confirmPassword")} error={errors.confirm?.message}>
            <Input id="cp-confirm" type="password" autoComplete="new-password" {...form.register("confirm")} />
          </FormField>
          <Button type="submit" disabled={form.formState.isSubmitting}>
            {t("save")}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}