export type Role = "company_admin" | "hr" | "finance" | "employee";

export type Me = {
  id: number | string;
  username: string;
  first_name: string;
  last_name: string;
  email: string;
  role: Role;
  company: number | string | null;
  company_name: string | null;
};