"use client";

import { appLanguage } from "@/lib/language";
import { useState } from "react";
import Link from "next/link";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const schema = z.object({ identifier: z.string().trim().min(1) });
type Values = z.infer<typeof schema>;

export default function ForgotPasswordPage() {
  const t = useTranslations("passwordReset");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { identifier: "" } });

  async function onSubmit(values: Values) {
    setError(null);
    try {
      const res = await fetch("/api/auth/forgot", {
        method: "POST",
        headers: { "content-type": "application/json", "x-app-language": appLanguage() },
        body: JSON.stringify(values),
      });
      if (res.status === 429) return setError(t("tooMany"));
      if (!res.ok) return setError(t("unreachable"));
      setSent(true);
    } catch {
      setError(t("unreachable"));
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle>{t("forgotTitle")}</CardTitle>
          {!sent && <CardDescription>{t("forgotSubtitle")}</CardDescription>}
        </CardHeader>
        <CardContent className="space-y-4">
          {sent ? (
            <p role="status" className="text-sm">
              {t("sent")}
            </p>
          ) : (
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
              <div className="space-y-1.5">
                <Label htmlFor="identifier">{t("identifier")}</Label>
                <Input id="identifier" autoComplete="username" maxLength={254} autoFocus {...register("identifier")} />
                {errors.identifier && <p className="text-sm text-destructive">{t("required")}</p>}
              </div>
              {error && (
                <p role="alert" className="text-sm text-destructive">
                  {error}
                </p>
              )}
              <Button type="submit" className="w-full" disabled={isSubmitting}>
                {isSubmitting ? t("sending") : t("sendLink")}
              </Button>
            </form>
          )}
          <p className="text-center text-sm">
            <Link href="/login" className="text-primary underline-offset-4 hover:underline">
              {t("backToLogin")}
            </Link>
          </p>
        </CardContent>
      </Card>
    </main>
  );
}
