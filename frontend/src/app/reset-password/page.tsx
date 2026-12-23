"use client";

import { appLanguage } from "@/lib/language";
import { Suspense, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const schema = z.object({ password: z.string(), confirm: z.string() });
type Values = z.infer<typeof schema>;

function ResetForm() {
  const t = useTranslations("passwordReset");
  const params = useSearchParams();
  const [link] = useState(() => ({ uid: params.get("uid") ?? "", token: params.get("token") ?? "" }));
  const [state, setState] = useState<"form" | "done" | "invalid">(link.uid && link.token ? "form" : "invalid");
  const [error, setError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError: setFieldError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { password: "", confirm: "" } });

  async function onSubmit(v: Values) {
    setError(null);
    if (v.password.length < 8) return setFieldError("password", { message: t("short") });
    if (v.password !== v.confirm) return setFieldError("confirm", { message: t("mismatch") });
    try {
      const res = await fetch("/api/auth/reset", {
        method: "POST",
        headers: { "content-type": "application/json", "x-app-language": appLanguage() },
        body: JSON.stringify({ uid: link.uid, token: link.token, password: v.password }),
      });
      if (res.ok) return setState("done");
      if (res.status === 429) return setError(t("tooMany"));
      if (res.status === 400) {
        const data = (await res.json().catch(() => ({}))) as { code?: string; password?: string[] };
        if (data.code === "invalid_link") return setState("invalid");
        if (data.password && data.password.length > 0) {
          return setFieldError("password", { message: data.password.join(" ") });
        }
      }
      setError(t("unreachable"));
    } catch {
      setError(t("unreachable"));
    }
  }

  const linkClass = "text-primary underline-offset-4 hover:underline";

  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle>{t("title")}</CardTitle>
          {state === "form" && <CardDescription>{t("subtitle")}</CardDescription>}
        </CardHeader>
        <CardContent className="space-y-4">
          {state === "done" && (
            <>
              <p role="status" className="text-sm">
                {t("done")}
              </p>
              <p className="text-center text-sm">
                <Link href="/login" className={linkClass}>
                  {t("backToLogin")}
                </Link>
              </p>
            </>
          )}
          {state === "invalid" && (
            <>
              <p role="alert" className="text-sm text-destructive">
                {t("invalidLink")}
              </p>
              <p className="text-center text-sm">
                <Link href="/forgot-password" className={linkClass}>
                  {t("requestNew")}
                </Link>
              </p>
            </>
          )}
          {state === "form" && (
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
              <div className="space-y-1.5">
                <Label htmlFor="new-password">{t("newPassword")}</Label>
                <Input
                  id="new-password"
                  type="password"
                  autoComplete="new-password"
                  maxLength={128}
                  autoFocus
                  {...register("password")}
                />
                {errors.password && <p className="text-sm text-destructive">{errors.password.message}</p>}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="confirm-password">{t("confirmPassword")}</Label>
                <Input
                  id="confirm-password"
                  type="password"
                  autoComplete="new-password"
                  maxLength={128}
                  {...register("confirm")}
                />
                {errors.confirm && <p className="text-sm text-destructive">{errors.confirm.message}</p>}
              </div>
              {error && (
                <p role="alert" className="text-sm text-destructive">
                  {error}
                </p>
              )}
              <Button type="submit" className="w-full" disabled={isSubmitting}>
                {isSubmitting ? t("saving") : t("submit")}
              </Button>
              <p className="text-center text-sm">
                <Link href="/login" className={linkClass}>
                  {t("backToLogin")}
                </Link>
              </p>
            </form>
          )}
        </CardContent>
      </Card>
    </main>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense fallback={null}>
      <ResetForm />
    </Suspense>
  );
}
