import type { Id } from "@/lib/models";

/** Tax year is named by its start year: 2026 = April 2026 to March 2027. */
export const currentTaxYear = (d: Date = new Date()) => (d.getMonth() >= 3 ? d.getFullYear() : d.getFullYear() - 1);

export const MONEY_RE = /^\d+(\.\d{1,2})?$/;

export type Declaration = {
  id: Id;
  employee: Id;
  tax_year: number;
  category: string;
  declared_amount: string;
  verified_amount: string | null;
  remarks: string;
  status: string; // pending, verified, rejected
  verifier_note: string;
  verified_at: string | null;
};

export type Opening = {
  id: Id;
  employee: Id;
  tax_year: number;
  taxable_income: string;
  tds_deducted: string;
  pf_paid: string;
  pt_paid: string;
  covers_through: string | null;
  note: string;
};

export type Adjustment = {
  id: Id;
  employee: Id;
  month: string;
  kind: string;
  amount: string;
  description: string;
};

export type RegimeChoice = { id: Id; employee: Id; tax_year: number; regime: string };

export type Computation = {
  id: Id;
  employee: Id;
  tax_year: number;
  month: string;
  regime: string;
  taxable_income_month: string;
  taxable_income_annual: string;
  annual_tax: string;
  tds_amount: string;
};

export type MyDeclaration = Omit<Declaration, "employee">;

export type DeductionCategory = {
  code: string;
  annual_limit: string | null;
  allowed_old: boolean;
  allowed_new: boolean;
};

export type TaxSummary = {
  tax_year: number;
  regime: { tax_year: number; regime: string; is_default: boolean; can_change: boolean };
  proof_cutoff_reached: boolean;
  declared_total: string;
  verified_total: string;
  declarations: { category: string; status: string; declared_amount: string; verified_amount: string | null; counted_now: string | null }[];
  opening: { taxable_income: string; tds_deducted: string; covers_through: string | null } | null;
  months: { month: string; regime: string; taxable_income_month: string; tds_amount: string }[];
  tds_deducted_so_far: string;
  projected: { as_of_month: string; taxable_income_annual: string; annual_tax: string } | null;
};