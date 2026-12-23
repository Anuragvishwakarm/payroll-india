"use client";

import { useState } from "react";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import { download } from "@/lib/api";
import { describeError } from "@/lib/errors";

type Kind = "pdf" | "xlsx";

/** PDF and Excel statement buttons. The API audits every download and refuses a draft. */
export function StatementButtons({ path, name }: { path: string; name: string }) {
  const t = useTranslations("statements");
  const [busy, setBusy] = useState<Kind | null>(null);

  async function get(kind: Kind) {
    setBusy(kind);
    try {
      await download(`${path}/statement?file=${kind}`, `${name}.${kind}`);
    } catch (e) {
      toast.error(describeError(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <Button variant="outline" disabled={busy !== null} onClick={() => get("pdf")}>
        <Download className="size-4" />
        {t("pdf")}
      </Button>
      <Button variant="outline" disabled={busy !== null} onClick={() => get("xlsx")}>
        <Download className="size-4" />
        {t("excel")}
      </Button>
    </>
  );
}
