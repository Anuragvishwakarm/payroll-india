"use client";

import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { FormField } from "@/components/form-field";
import { NativeSelect } from "@/components/native-select";
import { api } from "@/lib/api";
import { useChoices, type Choice } from "@/lib/choices";
import { useList } from "@/lib/crud";
import { describeError } from "@/lib/errors";
import { fieldError, handleSaveError } from "@/lib/form";
import type { Branch, Employee, NamedItem } from "@/lib/models";
import { canManage } from "@/lib/roles";
import { useMe } from "@/lib/use-me";

const schema = z.object({
  employee_code: z.string().trim().min(1),
  first_name: z.string().trim().min(1),
  last_name: z.string().trim(),
  gender: z.string().min(1),
  date_of_birth: z.string().min(1),
  email: z.string().trim(),
  phone: z.string().trim(),
  date_of_joining: z.string().min(1),
  date_of_exit: z.string(),
  status: z.string().min(1),
  branch: z.string().min(1),
  department: z.string(),
  designation: z.string(),
  tax_regime: z.string().min(1),
  pan: z.string().trim(),
  aadhaar_last4: z.string().trim(),
  uan: z.string().trim(),
  pf_number: z.string().trim(),
  esi_number: z.string().trim(),
  pf_applicable: z.boolean(),
  esi_applicable: z.boolean(),
  pt_applicable: z.boolean(),
  pf_on_full_wages: z.boolean(),
  bank_name: z.string().trim(),
  account_number: z.string().trim(),
  ifsc: z.string().trim(),
});
type Values = z.infer<typeof schema>;
type BoolKey = "pf_applicable" | "esi_applicable" | "pt_applicable" | "pf_on_full_wages";
type SelectKey = "gender" | "status" | "tax_regime" | "branch" | "department" | "designation";
type TextKey = Exclude<keyof Values, BoolKey | SelectKey>;

const NEW_VALUES: Values = {
  employee_code: "",
  first_name: "",
  last_name: "",
  gender: "",
  date_of_birth: "",
  email: "",
  phone: "",
  date_of_joining: "",
  date_of_exit: "",
  status: "active",
  branch: "",
  department: "",
  designation: "",
  tax_regime: "new",
  pan: "",
  aadhaar_last4: "",
  uan: "",
  pf_number: "",
  esi_number: "",
  pf_applicable: true,
  esi_applicable: true,
  pt_applicable: true,
  pf_on_full_wages: false,
  bank_name: "",
  account_number: "",
  ifsc: "",
};

function toValues(e: Employee): Values {
  return {
    employee_code: e.employee_code,
    first_name: e.first_name,
    last_name: e.last_name,
    gender: e.gender,
    date_of_birth: e.date_of_birth,
    email: e.email,
    phone: e.phone,
    date_of_joining: e.date_of_joining,
    date_of_exit: e.date_of_exit ?? "",
    status: e.status,
    branch: String(e.branch),
    department: e.department == null ? "" : String(e.department),
    designation: e.designation == null ? "" : String(e.designation),
    tax_regime: e.tax_regime,
    pan: e.pan,
    aadhaar_last4: e.aadhaar_last4,
    uan: e.uan,
    pf_number: e.pf_number,
    esi_number: e.esi_number,
    pf_applicable: e.pf_applicable,
    esi_applicable: e.esi_applicable,
    pt_applicable: e.pt_applicable,
    pf_on_full_wages: e.pf_on_full_wages,
    bank_name: e.bank_name,
    account_number: e.account_number,
    ifsc: e.ifsc,
  };
}

// Ids are numbers in the API; keep anything else (for example a UUID) as a string.
const toId = (v: string) => (/^\d+$/.test(v) ? Number(v) : v);

function toPayload(v: Values) {
  return {
    ...v,
    branch: toId(v.branch),
    department: v.department ? toId(v.department) : null,
    designation: v.designation ? toId(v.designation) : null,
    date_of_exit: v.date_of_exit || null,
  };
}

const named = (items: NamedItem[]): Choice[] =>
  items.map((i) => ({ value: String(i.id), label: i.name }));

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="grid gap-4 sm:grid-cols-2">{children}</div>
      </CardContent>
    </Card>
  );
}

export function EmployeeForm({ employeeId }: { employeeId?: string }) {
  const { data: me } = useMe();
  const writable = me ? canManage(me.role) : false;
  const choices = useChoices("employees", writable);
  const branches = useList<Branch>("branches");
  const departments = useList<NamedItem>("departments");
  const designations = useList<NamedItem>("designations");
  const employee = useQuery({
    queryKey: ["employee", employeeId],
    enabled: Boolean(employeeId),
    queryFn: () => api<Employee>(`employees/${employeeId}`),
  });

  const failed =
    branches.error ?? departments.error ?? designations.error ?? choices.error ?? employee.error;
  if (failed) return <p className="text-sm text-destructive">{describeError(failed)}</p>;

  const loading =
    !me ||
    branches.isPending ||
    departments.isPending ||
    designations.isPending ||
    (writable && choices.isPending) ||
    (Boolean(employeeId) && employee.isPending);
  // The form is built only when every list is loaded, so selects get their saved value.
  if (loading) return <Skeleton className="h-96 w-full" />;

  return (
    <EmployeeFormInner
      employee={employeeId ? employee.data : undefined}
      writable={writable}
      choices={choices.data ?? {}}
      branches={named(branches.data ?? [])}
      departments={named(departments.data ?? [])}
      designations={named(designations.data ?? [])}
    />
  );
}

function EmployeeFormInner({
  employee,
  writable,
  choices,
  branches,
  departments,
  designations,
}: {
  employee?: Employee;
  writable: boolean;
  choices: Record<string, Choice[]>;
  branches: Choice[];
  departments: Choice[];
  designations: Choice[];
}) {
  const t = useTranslations("employees");
  const f = useTranslations("employees.fields");
  const h = useTranslations("employees.hints");
  const c = useTranslations("common");
  const router = useRouter();
  const qc = useQueryClient();

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: employee ? toValues(employee) : NEW_VALUES,
  });
  const errors = form.formState.errors;
  const req = c("required");

  const save = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      employee
        ? api<Employee>(`employees/${employee.id}`, { method: "PATCH", json: payload })
        : api<Employee>("employees", { method: "POST", json: payload }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["employees"] });
      qc.invalidateQueries({ queryKey: ["employee"] });
    },
  });

  async function onSubmit(values: Values) {
    try {
      await save.mutateAsync(toPayload(values));
      toast.success(c("saved"));
      router.push("/employees");
    } catch (e) {
      handleSaveError(form, e);
    }
  }

  const text = (
    name: TextKey,
    label: string,
    opts: { type?: string; upper?: boolean; hint?: string } = {},
  ) => (
    <FormField id={`e-${name}`} label={label} hint={opts.hint} error={fieldError(errors[name], req)}>
      <Input
        id={`e-${name}`}
        type={opts.type}
        className={opts.upper ? "uppercase" : undefined}
        {...form.register(
          name,
          opts.upper ? { setValueAs: (v: string) => v.trim().toUpperCase() } : undefined,
        )}
      />
    </FormField>
  );

  const select = (name: SelectKey, label: string, items: Choice[], optional = false) => {
    const current = form.getValues(name);
    const all =
      current && !items.some((i) => i.value === current)
        ? [...items, { value: current, label: current }]
        : items;
    return (
      <FormField id={`e-${name}`} label={label} error={fieldError(errors[name], req)}>
        <NativeSelect id={`e-${name}`} {...form.register(name)}>
          <option value="">{optional ? t("none") : c("choose")}</option>
          {all.map((i) => (
            <option key={i.value} value={i.value}>
              {i.label}
            </option>
          ))}
        </NativeSelect>
      </FormField>
    );
  };

  const check = (name: BoolKey, label: string) => (
    <label className="flex items-center gap-2 text-sm">
      <input type="checkbox" className="size-4" {...form.register(name)} />
      {label}
    </label>
  );

  return (
    <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold">
          {employee ? `${t("editTitle")}: ${employee.full_name}` : t("newTitle")}
        </h1>
        {employee && (
          <p className="text-sm text-muted-foreground">
            {t("workState", { state: employee.work_state })}
          </p>
        )}
      </div>

      <fieldset disabled={!writable} className="min-w-0 space-y-4 border-0 p-0">
        <Section title={t("sections.personal")}>
          {text("employee_code", f("employeeCode"))}
          {select("gender", f("gender"), choices.gender ?? [])}
          {text("first_name", f("firstName"))}
          {text("last_name", f("lastName"))}
          {text("date_of_birth", f("dateOfBirth"), { type: "date" })}
          {text("email", f("email"), { type: "email" })}
          {text("phone", f("phone"))}
        </Section>

        <Section title={t("sections.job")}>
          {select("branch", f("branch"), branches)}
          {select("department", f("department"), departments, true)}
          {select("designation", f("designation"), designations, true)}
          {select("status", f("status"), choices.status ?? [])}
          {text("date_of_joining", f("dateOfJoining"), { type: "date" })}
          {text("date_of_exit", f("dateOfExit"), { type: "date" })}
        </Section>

        <Section title={t("sections.statutory")}>
          {select("tax_regime", f("taxRegime"), choices.tax_regime ?? [])}
          {text("pan", f("pan"), { upper: true, hint: h("pan") })}
          {text("aadhaar_last4", f("aadhaar"), { hint: h("aadhaar") })}
          {text("uan", f("uan"), { hint: h("uan") })}
          {text("pf_number", f("pfNumber"))}
          {text("esi_number", f("esiNumber"))}
          <div className="flex flex-col gap-2 sm:col-span-2">
            {check("pf_applicable", f("pfApplicable"))}
            {check("esi_applicable", f("esiApplicable"))}
            {check("pt_applicable", f("ptApplicable"))}
            {check("pf_on_full_wages", f("pfOnFullWages"))}
          </div>
        </Section>

        <Section title={t("sections.bank")}>
          {text("bank_name", f("bankName"))}
          {text("account_number", f("accountNumber"))}
          {text("ifsc", f("ifsc"), { upper: true, hint: h("ifsc") })}
        </Section>
      </fieldset>

      <div className="flex gap-2">
        {writable && (
          <Button type="submit" disabled={form.formState.isSubmitting}>
            {c("save")}
          </Button>
        )}
        <Button type="button" variant="outline" onClick={() => router.push("/employees")}>
          {t("back")}
        </Button>
      </div>
    </form>
  );
}