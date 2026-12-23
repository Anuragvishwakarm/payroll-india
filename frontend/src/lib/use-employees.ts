"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { employeeLabel } from "@/lib/employee-label";
import type { Employee, Id } from "@/lib/models";
import { useMe } from "@/lib/use-me";

/** Staff roles get the employee list; the employee role only ever sees its own records. */
export function useEmployeeNames() {
  const { data: me } = useMe();
  const staff = !!me && me.role !== "employee";
  const q = useQuery({
    queryKey: ["employees"],
    enabled: staff,
    queryFn: async () => {
      const d = await api<unknown>("employees");
      return (Array.isArray(d) ? d : ((d as { results?: Employee[] }).results ?? [])) as Employee[];
    },
  });
  const employees = q.data ?? [];
  const names = new Map(employees.map((e) => [String(e.id), employeeLabel(e)]));
  return {
    staff,
    employees,
    isPending: staff && q.isPending,
    nameOf: (id: Id) => names.get(String(id)) ?? String(id),
  };
}