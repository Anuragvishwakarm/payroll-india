"use client";

import { useTranslations } from "next-intl";
import { Badge } from "@/components/ui/badge";

const KNOWN = ["draft", "calculated", "approved", "locked"];

export function RunStatusBadge({ status }: { status: string }) {
  const t = useTranslations("payroll.status");
  return (
    <Badge variant={status === "approved" || status === "locked" ? "secondary" : "outline"}>
      {KNOWN.includes(status) ? t(status) : status}
    </Badge>
  );
}