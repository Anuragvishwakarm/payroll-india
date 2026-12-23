import type { Id } from "@/lib/models";

export type SettlementItem = {
  id: Id;
  settlement: Id;
  kind: string; // earning, deduction
  name: string;
  amount: string;
  is_taxable: boolean;
  note: string;
};

export type SettlementLine = {
  kind: string;
  code: string;
  name: string;
  amount: string;
  taxable_amount: string;
  note: string;
};

export type Settlement = {
  id: Id;
  employee: Id;
  employee_code: string;
  employee_name: string;
  exit_reason: string;
  notice_days_required: string;
  notice_days_served: string;
  notice_waived: boolean;
  waiver_note: string;
  leave_days_cap: string | null;
  leave_days_override: string | null;
  gratuity_override: string | null;
  bonus_override: string | null;
  status: string; // draft, calculated, approved, locked
  exit_date: string | null;
  final_month: string | null;
  gross_earnings: string;
  total_deductions: string;
  net_payable: string; // negative means recoverable from the employee
  taxable_total: string;
  warnings: unknown[];
  details: unknown;
  calculated_at: string | null;
  approved_at: string | null;
  locked_at: string | null;
  items: SettlementItem[];
  lines: SettlementLine[];
};

export const EDITABLE = ["draft", "calculated"];
