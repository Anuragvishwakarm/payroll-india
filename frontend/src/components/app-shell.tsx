"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { LogOut } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { isActive, menuFor, type NavItem } from "@/lib/nav";
import { displayName, useMe } from "@/lib/use-me";
import { LanguageSwitcher } from "@/components/language-switcher";

function NavLinks({ items, compact }: { items: NavItem[]; compact?: boolean }) {
  const t = useTranslations("nav");
  const pathname = usePathname();
  return (
    <>
      {items.map((item) => {
        const Icon = item.icon;
        const active = isActive(pathname, item.href);
        return (
          <Link
            key={item.key}
            href={item.href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex items-center gap-2 rounded-md px-3 py-2 text-sm hover:bg-muted",
              compact && "shrink-0 whitespace-nowrap",
              active && "bg-muted font-medium",
            )}
          >
            <Icon className="size-4" />
            {t(item.key)}
          </Link>
        );
      })}
    </>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const t = useTranslations();
  const router = useRouter();
  const qc = useQueryClient();
  const { data: me, isPending, isError } = useMe();

  async function signOut() {
    try {
      await fetch("/api/auth/logout", { method: "POST" });
    } finally {
      qc.clear();
      router.replace("/login");
    }
  }

  if (isPending) {
    return (
      <div className="flex min-h-screen">
        <Skeleton className="hidden w-60 md:block" />
        <div className="flex-1 space-y-4 p-6">
          <Skeleton className="h-10 w-1/3" />
          <Skeleton className="h-40 w-full" />
        </div>
      </div>
    );
  }

  if (isError || !me) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-4">
        <p className="text-sm text-muted-foreground">{t("shell.loadFailed")}</p>
        <Button variant="outline" onClick={signOut}>
          {t("shell.signOut")}
        </Button>
      </div>
    );
  }

  const items = menuFor(me.role);

  return (
    <div className="flex min-h-screen">
      <aside className="hidden w-60 shrink-0 flex-col border-r bg-muted/40 md:flex">
        <div className="px-4 py-4 text-base font-semibold">{t("app.name")}</div>
        <nav className="flex flex-1 flex-col gap-1 px-2" aria-label="Main">
          <NavLinks items={items} />
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between gap-3 border-b px-4 py-3">
          <div className="min-w-0">
            <div className="truncate text-sm font-medium">{displayName(me)}</div>
            <div className="truncate text-xs text-muted-foreground">
              {me.company_name ?? "-"}
            </div>
          </div>
          <div className="flex items-center gap-2">
            <LanguageSwitcher />
            <Badge variant="secondary">{t(`roles.${me.role}`)}</Badge>
            <Button variant="ghost" size="sm" onClick={signOut}>
              <LogOut className="size-4" />
              {t("shell.signOut")}
            </Button>
          </div>
        </header>

        <nav
          className="flex gap-1 overflow-x-auto border-b px-2 py-2 md:hidden"
          aria-label="Main (mobile)"
        >
          <NavLinks items={items} compact />
        </nav>

        <main className="flex-1 p-4 md:p-6">{children}</main>
      </div>
    </div>
  );
}