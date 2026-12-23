"use client";

import { useState } from "react";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { appLanguage } from "@/lib/language";

export function ActiveSessions() {
  const t = useTranslations("account");
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  async function endOthers() {
    setBusy(true);
    try {
      const res = await fetch("/api/auth/sessions", {
        method: "POST",
        headers: { "x-app-language": appLanguage() },
        cache: "no-store",
      });
      if (res.ok) {
        toast.success(t("sessionsDone"));
        setOpen(false);
      } else {
        toast.error(res.status === 429 ? t("tooMany") : res.status === 401 ? t("sessionExpired") : t("failed"));
      }
    } catch {
      toast.error(t("failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Card className="max-w-md">
        <CardHeader>
          <CardTitle>{t("sessionsTitle")}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-muted-foreground">{t("sessionsText")}</p>
          <Button type="button" variant="outline" onClick={() => setOpen(true)}>
            {t("sessionsButton")}
          </Button>
        </CardContent>
      </Card>
      <Dialog open={open} onOpenChange={(next) => !busy && setOpen(next)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("sessionsConfirmTitle")}</DialogTitle>
            <DialogDescription>{t("sessionsConfirmBody")}</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button type="button" variant="outline" disabled={busy} onClick={() => setOpen(false)}>
              {t("sessionsCancel")}
            </Button>
            <Button type="button" disabled={busy} onClick={endOthers}>
              {t("sessionsConfirm")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}