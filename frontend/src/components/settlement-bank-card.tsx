"use client";

import { useState } from "react";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { download } from "@/lib/api";
import { describeError } from "@/lib/errors";

export function SettlementBankCard() {
  const t = useTranslations("reports");
  const [month, setMonth] = useState(() => new Date().toISOString().slice(0, 7));
  const [busy, setBusy] = useState(false);

  async function getFile() {
    setBusy(true);
    try {
      await download(`settlements/records/bank-file?month=${month}`, `settlement-bank-${month}.csv`);
    } catch (e) {
      toast.error(describeError(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("settlementBank")}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <p className="text-xs text-muted-foreground">{t("settlementBankHint")}</p>
        <div className="flex flex-wrap items-center gap-2">
          <Input type="month" aria-label={t("settlementBankMonth")} className="w-44" value={month} onChange={(e) => setMonth(e.target.value)} />
          <Button size="sm" variant="outline" disabled={!/^\d{4}-\d{2}$/.test(month) || busy} onClick={getFile}>
            <Download className="size-4" />
            {t("settlementBankDownload")}
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}