"use client";

import { useParams } from "next/navigation";
import { EmployeeSalaryPage } from "@/components/employee-salary";

export default function EmployeeSalaryRoute() {
  const { id } = useParams<{ id: string }>();
  return <EmployeeSalaryPage key={id} id={id} />;
}