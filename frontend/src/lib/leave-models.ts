import type { Id } from "@/lib/models";

export type LeaveType = {
  id: Id;
  code: string;
  name: string;
  is_paid: boolean;
  annual_quota: string;
  carry_forward_limit: string;
  is_active: boolean;
  is_encashable?: boolean;
};

export type LeaveBalance = {
  id: Id;
  employee: Id;
  leave_type: Id;
  leave_year: number;
  opening: string;
  credited: string;
  used: string;
  available: string;
};

export type LeaveRequest = {
  id: Id;
  employee: Id;
  leave_type: Id;
  from_date: string;
  to_date: string;
  days: string;
  reason: string;
  status: string; // pending, approved, rejected, cancelled
  decided_by: Id | null;
  decided_at: string | null;
  decision_note: string;
};

/** Leave year runs April to March and is named by its start year. */
export function leaveYearFor(day: Date = new Date()): number {
  return day.getMonth() >= 3 ? day.getFullYear() : day.getFullYear() - 1;
}