import type { Id } from "@/lib/models";

export type SalaryComponent = {
  id: Id;
  code: string;
  name: string;
  category: string;
  is_taxable: boolean;
  is_active: boolean;
};

export type StructureLine = {
  id: Id;
  structure: Id;
  component: Id;
  calc_type: string;
  value: string; // money and percent values are strings with 2 decimals
  order: number;
};

export type SalaryStructure = {
  id: Id;
  name: string;
  description: string;
  is_active: boolean;
  lines: StructureLine[];
};

// Shape of analyze() in salary/services.py: all amounts are monthly strings.
export type Breakdown = {
  monthly_ctc?: string;
  components?: Record<string, string>; // keyed by component code
  wages?: string;
  excluded_components?: string;
  statutory_wages?: string;
  wage_rule_ok?: boolean;
};

export type EmployeeSalary = {
  id: Id;
  employee: Id;
  structure: Id;
  annual_ctc: string;
  effective_from: string; // YYYY-MM-DD
  breakdown?: Breakdown | null;
};