import type { Role } from "@/lib/types";

// Same split as the backend: PREPARE and APPROVE in apps/payroll/views.py
export const canPrepare = (role: Role) => role === "company_admin" || role === "hr";
export const canApprove = (role: Role) => role === "company_admin" || role === "finance";