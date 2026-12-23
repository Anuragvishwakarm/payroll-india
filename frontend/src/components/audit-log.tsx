"use client";

import { useEffect, useState } from "react";
import { useTranslations } from "next-intl";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { NativeSelect } from "@/components/native-select";
import { Pager } from "@/components/pager";
import { api } from "@/lib/api";
import { describeError } from "@/lib/errors";
import { dateTime, monthLabel } from "@/lib/month";
import { DEFAULT_PAGE_SIZE, useDebounced, type Page } from "@/lib/paging";

type Entry = {
  id: number | string;
  created_at: string;
  username: string;
  role: string;
  action: string;
  run_ref: number | null;
  run_month: string | null;
  payslip_ref: number | null;
  employee_code: string;
  detail?: string;
  record_count: number;
  file_name: string;
  sha256: string;
  ip_address: string | null;
};

const ACTIONS = [
  "payslip_pdf", "payslips_zip", "bank_file", "salary_register", "run_approved", "run_reopened", "run_locked",
  "pf_ecr", "esi_return", "pt_challan", "tds_return", "variance_report", "settlement_approved",
  "settlement_reopened", "settlement_locked", "notice_waiver", "settlement_pdf", "settlement_bank",
  "decl_verified", "decl_rejected", "decl_unverified", "regime_changed",
  "user_created", "user_updated", "user_activated", "user_deactivated", "user_password_reset",
  "adjustment_added", "adjustment_changed", "adjustment_removed",
  "loan_created", "loan_changed", "loan_approved", "loan_cancelled", "loan_emi_skipped", "loan_closed",
  "bonus_calculated", "bonus_line_changed", "bonus_posted", "bonus_deleted",
  "lwf_rule_added", "lwf_rule_changed", "lwf_rule_removed", "lwf_statement",
  "arrears_calculated", "arrears_line_changed", "arrears_posted", "arrears_deleted",
  "ot_rate_changed", "adjustment_bulk", "loan_policy_set",
  "loan_statement", "bonus_statement", "arrears_statement",
  "pwd_reset_requested", "pwd_reset_completed",
  "sessions_ended",
];

export function AuditLog() {
  const t = useTranslations("audit");
  const [action, setAction] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  const term = useDebounced(search.trim());

  const list = useQuery({
    queryKey: ["audit/logs", action, term, page, pageSize],
    queryFn: () => {
      const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
      if (action) params.set("action", action);
      if (term) params.set("search", term);
      return api<Page<Entry>>(`audit/logs?${params}`);
    },
    placeholderData: keepPreviousData,
  });

  // A page that no longer exists (the list got shorter) falls back to the first page.
  useEffect(() => {
    if (list.isError && page > 1) setPage(1);
  }, [list.isError, page]);

  const known = new Set(ACTIONS);
  const rows = list.data?.results ?? [];
  const count = list.data?.count ?? 0;

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
        <CardTitle>{t("title")}</CardTitle>
        <div className="flex flex-wrap items-center gap-2">
          <Input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder={t("searchPlaceholder")}
            aria-label={t("searchPlaceholder")}
            className="w-72"
          />
          <NativeSelect
            aria-label={t("action")}
            value={action}
            onChange={(e) => {
              setAction(e.target.value);
              setPage(1);
            }}
          >
            <option value="">{t("allActions")}</option>
            {ACTIONS.map((a) => (
              <option key={a} value={a}>
                {t(`actions.${a}`)}
              </option>
            ))}
          </NativeSelect>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        <p className="text-xs text-muted-foreground">{t("hintPaged")}</p>
        {list.isPending ? (
          <Skeleton className="h-24 w-full" />
        ) : list.isError && !list.data ? (
          <p className="text-sm text-destructive">{describeError(list.error)}</p>
        ) : rows.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("none")}</p>
        ) : (
          <>
            <div className={list.isPlaceholderData ? "opacity-60" : ""}>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>{t("when")}</TableHead>
                    <TableHead>{t("user")}</TableHead>
                    <TableHead>{t("action")}</TableHead>
                    <TableHead>{t("about")}</TableHead>
                    <TableHead className="text-right">{t("records")}</TableHead>
                    <TableHead>{t("file")}</TableHead>
                    <TableHead>{t("ip")}</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((e) => (
                    <TableRow key={e.id}>
                      <TableCell className="whitespace-nowrap">{dateTime(e.created_at)}</TableCell>
                      <TableCell>
                        {e.username} <span className="text-xs text-muted-foreground">({e.role})</span>
                      </TableCell>
                      <TableCell>{known.has(e.action) ? t(`actions.${e.action}`) : e.action}</TableCell>
                      <TableCell>
                        {[e.run_month ? monthLabel(e.run_month) : "", e.employee_code].filter(Boolean).join(", ") || "-"}
                        {e.detail && <span className="block text-xs text-muted-foreground">{e.detail}</span>}
                      </TableCell>
                      <TableCell className="text-right">{e.record_count || "-"}</TableCell>
                      <TableCell className="max-w-48">
                        <span className="block truncate">{e.file_name || "-"}</span>
                        {e.sha256 && (
                          <span className="block truncate font-mono text-xs text-muted-foreground" title={e.sha256}>
                            {e.sha256.slice(0, 16)}...
                          </span>
                        )}
                      </TableCell>
                      <TableCell>{e.ip_address ?? "-"}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
            <Pager
              page={page}
              pageSize={pageSize}
              count={count}
              onPage={setPage}
              onSize={(n) => {
                setPageSize(n);
                setPage(1);
              }}
            />
          </>
        )}
      </CardContent>
    </Card>
  );
}
