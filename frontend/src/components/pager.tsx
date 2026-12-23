"use client";

import { useTranslations } from "next-intl";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { NativeSelect } from "@/components/native-select";
import { PAGE_SIZES } from "@/lib/paging";

type Props = {
  page: number;
  pageSize: number;
  count: number;
  onPage: (page: number) => void;
  onSize: (size: number) => void;
};

export function Pager({ page, pageSize, count, onPage, onSize }: Props) {
  const t = useTranslations("paging");
  const pages = Math.max(1, Math.ceil(count / pageSize));
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 pt-3 text-sm">
      <span className="text-muted-foreground">{t("total", { count })}</span>
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-2 text-muted-foreground">
          {t("perPage")}
          <NativeSelect
            aria-label={t("perPage")}
            value={String(pageSize)}
            onChange={(e) => onSize(Number(e.target.value))}
            className="w-20"
          >
            {PAGE_SIZES.map((n) => (
              <option key={n} value={String(n)}>
                {n}
              </option>
            ))}
          </NativeSelect>
        </label>
        <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          <ChevronLeft className="size-4" />
          {t("previous")}
        </Button>
        <span>{t("pageOf", { page, pages })}</span>
        <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          {t("next")}
          <ChevronRight className="size-4" />
        </Button>
      </div>
    </div>
  );
}
