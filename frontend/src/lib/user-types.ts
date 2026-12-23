import type { Id } from "@/lib/models";

export type UserRec = {
  id: Id;
  username: string;
  first_name: string;
  last_name: string;
  email: string;
  role: string;
  is_active: boolean;
  last_login: string | null;
  date_joined: string;
  is_self: boolean;
  employee: { id: Id; employee_code: string; full_name: string } | null;
};

export const USER_ROLES = ["company_admin", "hr", "finance", "employee"] as const;