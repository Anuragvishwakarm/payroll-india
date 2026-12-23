"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { NativeSelect } from "@/components/native-select";
import { Pager } from "@/components/pager";
import { api } from "@/lib/api";
import { useList } from "@/lib/crud";
import { describeError } from "@/lib/errors";
import type { Branch, Employee, Id, NamedItem } from "@/lib/models";
import { DEFAULT_PAGE_SIZE, useDebounced, type Page } from "@/lib/paging";
import { canManage } from "@/lib/roles";
import { useMe } from "@/lib/use-me";

const STATUSES = ["active", "on_notice", "exited"] as const;

function nameOf(items: NamedItem[] | undefined, id: Id | null): string {
  if (id == null) return "-";
  return items?.find((i) => String(i.id) === String(id))?.name ?? "-";
}

export default function EmployeesPage() {
  const t = useTranslations("employees");
  const c = useTranslations("common");
  const router = useRouter();
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;

  const branches = useList<Branch>("branches");
  const departments = useList<NamedItem>("departments");

  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  const term = useDebounced(search.trim());

  // The server searches and pages. The key starts with "employees", so saving an employee refreshes this list too.
  const list = useQuery({
    queryKey: ["employees", "page", term, status, page, pageSize],
    queryFn: () => {
      const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
      if (term) params.set("search", term);
      if (status) params.set("status", status);
      return api<Page<Employee>>(`employees?${params}`);
    },
    placeholderData: keepPreviousData,
  });

  // A page that no longer exists (the list got shorter) falls back to the first page.
  useEffect(() => {
    if (list.isError && page > 1) setPage(1);
  }, [list.isError, page]);

  const rows = list.data?.results ?? [];
  const count = list.data?.count ?? 0;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">{t("title")}</h1>
        {writable && (
          <Button size="sm" onClick={() => router.push("/employees/new")}>
            <Plus className="size-4" />
            {t("add")}
          </Button>
        )}
      </div>

      <div className="flex flex-col gap-2 sm:flex-row">
        <Input
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          placeholder={t("searchPlaceholder")}
          aria-label={t("searchPlaceholder")}
          className="sm:max-w-sm"
        />
        <NativeSelect
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setPage(1);
          }}
          aria-label={t("columns.status")}
          className="sm:w-48"
        >
          <option value="">{t("allStatuses")}</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {t(`statusValues.${s}`)}
            </option>
          ))}
        </NativeSelect>
      </div>

      <Card>
        <CardContent className="pt-6">
          {list.isPending ? (
            <Skeleton className="h-40 w-full" />
          ) : list.isError && !list.data ? (
            <p className="text-sm text-destructive">{describeError(list.error)}</p>
          ) : rows.length === 0 ? (
            <p className="text-sm text-muted-foreground">{c("empty")}</p>
          ) : (
            <>
              <div className={list.isPlaceholderData ? "opacity-60" : ""}>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>{t("columns.code")}</TableHead>
                      <TableHead>{t("columns.name")}</TableHead>
                      <TableHead>{t("columns.branch")}</TableHead>
                      <TableHead>{t("columns.department")}</TableHead>
                      <TableHead>{t("columns.joined")}</TableHead>
                      <TableHead>{t("columns.status")}</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((e) => (
                      <TableRow key={e.id}>
                        <TableCell>
                          <Link href={`/employees/${e.id}`} className="font-medium hover:underline">
                            {e.employee_code}
                          </Link>
                        </TableCell>
                        <TableCell>{e.full_name}</TableCell>
                        <TableCell>{nameOf(branches.data, e.branch)}</TableCell>
                        <TableCell>{nameOf(departments.data, e.department)}</TableCell>
                        <TableCell>{e.date_of_joining}</TableCell>
                        <TableCell>
                          <Badge variant={e.status === "active" ? "secondary" : "outline"}>
                            {STATUSES.includes(e.status as (typeof STATUSES)[number])
                              ? t(`statusValues.${e.status}`)
                              : e.status}
                          </Badge>
                        </TableCell>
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
    </div>
  );
}
