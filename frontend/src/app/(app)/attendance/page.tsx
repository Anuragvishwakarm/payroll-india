"use client";

import { useTranslations } from "next-intl";
import { LeaveBalances } from "@/components/leave-balances";
import { LeaveRequests } from "@/components/leave-requests";
import { LeaveTypes } from "@/components/leave-types";
import { MonthlyAttendance } from "@/components/monthly-attendance";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useMe } from "@/lib/use-me";

export default function AttendancePage() {
  const t = useTranslations("attendance");
  const { data: me } = useMe();
  if (!me) return <Skeleton className="h-64 w-full" />;
  const isEmployee = me.role === "employee"; // employees only see their own leave

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{isEmployee ? t("myLeave") : t("title")}</h1>
      <Tabs defaultValue={isEmployee ? "requests" : "monthly"}>
        <TabsList>
          {!isEmployee && <TabsTrigger value="monthly">{t("tabs.monthly")}</TabsTrigger>}
          <TabsTrigger value="requests">{t("tabs.requests")}</TabsTrigger>
          <TabsTrigger value="balances">{t("tabs.balances")}</TabsTrigger>
          {!isEmployee && <TabsTrigger value="types">{t("tabs.types")}</TabsTrigger>}
        </TabsList>
        {!isEmployee && (
          <TabsContent value="monthly" className="mt-4">
            <MonthlyAttendance />
          </TabsContent>
        )}
        <TabsContent value="requests" className="mt-4">
          <LeaveRequests />
        </TabsContent>
        <TabsContent value="balances" className="mt-4">
          <LeaveBalances />
        </TabsContent>
        {!isEmployee && (
          <TabsContent value="types" className="mt-4">
            <LeaveTypes />
          </TabsContent>
        )}
      </Tabs>
    </div>
  );
}