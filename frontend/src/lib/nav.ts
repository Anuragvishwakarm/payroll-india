import {
  Banknote,
  Building2,
  CalendarCheck,
  FileBarChart,
  FileText,
  KeyRound,
  LayoutDashboard,
  Receipt,
  ScrollText,
  UserCog,
  UserMinus,
  Users,
  Wallet,
  Coins,
  Gift,
  Landmark,
  TrendingUp,
  type LucideIcon,
} from "lucide-react";
import type { Role } from "@/lib/types";

export type NavItem = {
  key: string; // label is messages: nav.<key>
  href: string;
  icon: LucideIcon;
  roles: Role[];
};

const ALL: Role[] = ["company_admin", "hr", "finance", "employee"];
const STAFF: Role[] = ["company_admin", "hr"];
const MONEY: Role[] = ["company_admin", "hr", "finance"];

export const NAV_ITEMS: NavItem[] = [
  { key: "dashboard", href: "/", icon: LayoutDashboard, roles: ALL },
  { key: "organisation", href: "/organisation", icon: Building2, roles: STAFF },
  { key: "employees", href: "/employees", icon: Users, roles: STAFF },
  { key: "salary", href: "/salary", icon: Wallet, roles: STAFF },
  { key: "attendance", href: "/attendance", icon: CalendarCheck, roles: STAFF },
  { key: "payroll", href: "/payroll", icon: Banknote, roles: MONEY },
  { key: "payslips", href: "/payslips", icon: FileText, roles: MONEY },
  { key: "tax", href: "/tax", icon: Receipt, roles: MONEY },
  { key: "settlements", href: "/settlements", icon: UserMinus, roles: MONEY },
  { key: "loans", href: "/loans", icon: Coins, roles: MONEY },
  { key: "bonus", href: "/bonus", icon: Gift, roles: MONEY },
  { key: "lwf", href: "/lwf", icon: Landmark, roles: MONEY },
  { key: "arrears", href: "/arrears", icon: TrendingUp, roles: MONEY },
  { key: "reports", href: "/reports", icon: FileBarChart, roles: MONEY },
  { key: "audit", href: "/audit", icon: ScrollText, roles: ["company_admin"] },
  { key: "users", href: "/users", icon: UserCog, roles: ["company_admin"] },
  { key: "myLeave", href: "/attendance", icon: CalendarCheck, roles: ["employee"] },
  { key: "myPayslips", href: "/my/payslips", icon: FileText, roles: ["employee"] },
  { key: "myTax", href: "/my/tax", icon: Receipt, roles: ["employee"] },
  { key: "mySettlement", href: "/my/settlement", icon: UserMinus, roles: ["employee"] },
  { key: "myLoans", href: "/my/loans", icon: Coins, roles: ["employee"] },
  { key: "account", href: "/account", icon: KeyRound, roles: ALL },
];

export function menuFor(role: Role): NavItem[] {
  return NAV_ITEMS.filter((item) => item.roles.includes(role));
}

export function isActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(href + "/");
}