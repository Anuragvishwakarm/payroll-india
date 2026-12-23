"use client";

import { ActiveSessions } from "@/components/active-sessions";
import { ChangePassword } from "@/components/change-password";

export default function AccountRoute() {
  return (
    <div className="space-y-6">
      <ChangePassword />
      <ActiveSessions />
    </div>
  );
}