export type Id = number | string;

export type NamedItem = { id: Id; name: string };

export type Company = {
  id: Id;
  name: string;
  legal_name: string;
  pan: string;
  tan: string;
  pf_code: string;
  esi_code: string;
  overtime_multiplier: string;
  loan_max_amount: string | null;
  advance_max_amount: string | null;
  loan_max_emi_percent: string | null;
  loan_one_at_a_time: boolean;
  notify_payslip: boolean;
  notify_leave: boolean;
  notify_approval: boolean;
  state: string;
  address: string;
  is_active: boolean;
};

export type Branch = {
  id: Id;
  name: string;
  state: string;
  pt_registration_number: string;
  weekly_offs: number[];
  address: string;
  is_active: boolean;
};

export type Employee = {
  id: Id;
  user: Id | null;
  employee_code: string;
  first_name: string;
  last_name: string;
  full_name: string;
  gender: string;
  date_of_birth: string;
  date_of_joining: string;
  date_of_exit: string | null;
  status: string;
  branch: Id;
  department: Id | null;
  designation: Id | null;
  email: string;
  phone: string;
  tax_regime: string;
  pan: string;
  aadhaar_last4: string;
  uan: string;
  pf_number: string;
  esi_number: string;
  pf_applicable: boolean;
  esi_applicable: boolean;
  pt_applicable: boolean;
  pf_on_full_wages: boolean;
  bank_name: string;
  account_number: string;
  ifsc: string;
  work_state: string;
};
