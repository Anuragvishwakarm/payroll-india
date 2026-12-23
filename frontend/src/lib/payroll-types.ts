import type { Id } from "@/lib/models";

export type RunTotals = {
  payslips: number;
  gross: string | null;
  deductions: string | null;
  net: string | null;
  employer_contributions: string | null;
};

export type PayrollRun = {
  id: Id;
  month: string; // first day of the month
  status: string; // draft, calculated, approved, locked
  issues: unknown[]; // blocking problems; shape is shown as text
  calculated_at: string | null;
  approved_at: string | null;
  locked_at: string | null;
  totals: RunTotals;
};

export type PayslipLine = {
  kind: string; // earning, deduction, employer
  code: string;
  name: string;
  amount: string;
  note: string;
};

export type Payslip = {
  id: Id;
  run: Id;
  month: string;
  employee: Id;
  employee_code: string;
  employee_name: string;
  month_days: number;
  paid_days: string;
  lop_days: string;
  gross_earnings: string;
  total_deductions: string;
  net_pay: string;
  employer_contributions: string;
  warnings: unknown[];
  lines: PayslipLine[];
};
export type PayrollAdjustment = {
  id: Id;
  employee: Id;
  employee_code: string;
  employee_name: string;
  month: string; // first day of the month
  kind: string; // bonus, arrears, overtime, reimbursement, other_earning, advance_recovery, other_deduction
  amount: string;
  is_taxable: boolean;
  note: string;
};

export type LoanInstallment = {
  id: Id;
  month: string; // first day of the month
  amount: string;
  status: string; // scheduled, deducted, skipped, settled
  skip_reason: string;
};

export type Loan = {
  id: Id;
  employee: Id;
  employee_code: string;
  employee_name: string;
  kind: string; // loan, advance
  principal: string;
  installments: number;
  start_month: string; // first day of the month of the first EMI
  purpose: string;
  status: string; // draft, approved, closed, cancelled
  approved_at: string | null;
  closed_at: string | null;
  close_note: string;
  emi: string;
  outstanding: string;
  recovered: string;
  schedule: LoanInstallment[];
};

export type BonusLine = {
  id: Id;
  employee: Id;
  employee_code: string;
  employee_name: string;
  months_counted: number;
  paid_days: string;
  wage_base: string;
  calculated_amount: string;
  amount: string;
  included: boolean;
  reason: string;
};

export type BonusRun = {
  id: Id;
  fy_start: number; // 2026 means April 2026 to March 2027
  fy_label: string;
  pay_month: string; // first day of the month
  rate: string;
  wage_ceiling: string;
  eligibility_limit: string;
  min_days: number;
  status: string; // draft, calculated, posted
  calculated_at: string | null;
  posted_at: string | null;
  line_count: number;
  payable_count: number;
  total_amount: string;
  lines?: BonusLine[]; // only in the detail
};

export type LwfRule = {
  id: Id;
  state: string;
  employee_amount: string;
  employer_amount: string;
  months: number[]; // calendar months (1 to 12) in which LWF is deducted
  wage_above: string; // exclusive lower limit of the monthly gross
  wage_up_to: string | null; // inclusive upper limit; null = none
  effective_from: string;
  effective_to: string | null;
  source: string;
};

export type ArrearsLine = {
  id: Id;
  month: string; // first day of the month the arrears are for
  old_monthly: string;
  new_monthly: string;
  month_days: number;
  paid_days: string; // days counted
  calculated_amount: string;
  amount: string;
  included: boolean;
  reason: string;
};

export type ArrearsStatement = {
  id: Id;
  employee: Id;
  employee_code: string;
  employee_name: string;
  revision: Id;
  effective_from: string; // the salary revision's date
  pay_month: string; // first day of the month the arrears are paid in
  status: string; // draft, calculated, posted
  calculated_at: string | null;
  posted_at: string | null;
  line_count: number;
  payable_count: number;
  total_amount: string;
  lines?: ArrearsLine[]; // only in the detail
};
