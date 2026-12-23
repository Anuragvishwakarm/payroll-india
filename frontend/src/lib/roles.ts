import type { Role } from "@/lib/types";

// Mirrors backend CanManage: everyone in the company reads; only admin and HR write.
export function canManage(role: Role): boolean {
  return role === "company_admin" || role === "hr";
}