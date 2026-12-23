"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Wallet } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmployeeForm } from "@/components/employee-form";

export default function EditEmployeePage() {
  const { id } = useParams<{ id: string }>();
  const t = useTranslations("employees");
  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        <Button variant="outline" size="sm" render={<Link href={`/employees/${id}/salary`} />}>
          <Wallet className="size-4" />
          {t("salaryButton")}
        </Button>
      </div>
      <EmployeeForm key={id} employeeId={id} />
    </div>
  );
}