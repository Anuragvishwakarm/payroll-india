"use client";

import { useState } from "react";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useQueryClient } from "@tanstack/react-query";
import { Download, Upload } from "lucide-react";
import { parseTable } from "@/components/bulk-upload";
import { FormField } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

const COLUMNS = ["employee_code", "type", "kind", "amount", "taxable", "note"];
const thisMonth = () => new Date().toLocaleDateString("en-CA").slice(0, 7);

function firstMessage(body: unknown): string {
  if (typeof body === "string") return body;
  if (Array.isArray(body)) return body.map(firstMessage).find(Boolean) ?? "";
  if (body && typeof body === "object") {
    for (const value of Object.values(body)) {
      const message = firstMessage(value);
      if (message) return message;
    }
  }
  return "";
}

export function AdjustmentUpload({ defaultMonth }: { defaultMonth: string }) {
  const t = useTranslations("payrollAdjustments.upload");
  const c = useTranslations("common");
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [month, setMonth] = useState(thisMonth());
  const [text, setText] = useState("");
  const [allowDuplicates, setAllowDuplicates] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problems, setProblems] = useState<{ row: number; code: string; messages: string[] }[]>([]);

  function reset() {
    setText("");
    setProblems([]);
    setAllowDuplicates(false);
  }

  async function loadFile(file: File | undefined) {
    if (!file) return;
    setText(await file.text());
    setProblems([]);
  }

  function downloadTemplate() {
    const csv =
      "employee_code,type,amount,taxable,note\r\n" +
      "E001,bonus,5000,yes,Festival bonus\r\n" +
      "E002,reimbursement,1200,,Travel claim\r\n" +
      "E003,advance_recovery,2000,,Salary advance\r\n";
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "adjustments-template.csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  async function submit() {
    const table = parseTable(text);
    if (table.length < 2) {
      toast.error(t("empty"));
      return;
    }
    const header = table[0].map((h) => h.trim().toLowerCase());
    const at = (name: string) => header.indexOf(name);
    if (at("employee_code") < 0 || at("amount") < 0 || (at("type") < 0 && at("kind") < 0)) {
      toast.error(t("needColumns"));
      return;
    }
    const rows = table.slice(1).map((cells) => {
      const row: Record<string, string> = {};
      COLUMNS.forEach((name) => {
        const i = at(name);
        const value = i >= 0 ? (cells[i] ?? "").trim() : "";
        if (value !== "" || name === "employee_code") row[name] = value;
      });
      return row;
    });

    setBusy(true);
    setProblems([]);
    try {
      const res = await fetch("/api/proxy/payroll/adjustments/bulk", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ month: `${month}-01`, rows, allow_duplicates: allowDuplicates }),
      });
      if (res.status === 401) {
        window.location.href = "/login";
        return;
      }
      const body = (await res.json().catch(() => null)) as unknown;
      const obj = body && typeof body === "object" && !Array.isArray(body) ? (body as Record<string, unknown>) : null;
      if (res.ok) {
        toast.success(t("done", { count: Number(obj?.saved ?? rows.length) }));
        const warnings = Array.isArray(obj?.warnings) ? (obj?.warnings as string[]) : [];
        if (warnings.length > 0) toast.warning(warnings.join(" "));
        qc.invalidateQueries({ queryKey: ["payroll/adjustments"] });
        qc.invalidateQueries({ queryKey: ["payroll/runs"] }); // a calculated run goes back to draft
        setOpen(false);
        reset();
      } else if (obj && obj.errors && typeof obj.errors === "object") {
        const found = Object.entries(obj.errors as Record<string, string[]>)
          .map(([n, messages]) => ({
            row: Number(n),
            code: rows[Number(n) - 1]?.employee_code ?? "",
            messages,
          }))
          .sort((a, b) => a.row - b.row);
        setProblems(found);
        toast.error(t("rejected"));
      } else {
        toast.error(firstMessage(body) || t("failed"));
      }
    } catch {
      toast.error(t("failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Button
        size="sm"
        variant="outline"
        onClick={() => {
          setMonth(defaultMonth || thisMonth());
          setOpen(true);
        }}
      >
        <Upload className="size-4" />
        {t("button")}
      </Button>
      <Dialog
        open={open}
        onOpenChange={(o) => {
          setOpen(o);
          if (!o) reset();
        }}
      >
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>{t("title")}</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <p className="text-xs text-muted-foreground">{t("hint")}</p>
            <FormField id="au-month" label={t("month")}>
              <Input id="au-month" type="month" className="w-44" value={month} onChange={(e) => setMonth(e.target.value)} />
            </FormField>
            <div className="flex flex-wrap items-center gap-2">
              <input type="file" accept=".csv,.txt" className="text-sm" onChange={(e) => loadFile(e.target.files?.[0])} />
              <Button type="button" variant="ghost" size="sm" onClick={downloadTemplate}>
                <Download className="size-4" />
                {t("template")}
              </Button>
            </div>
            <Textarea
              rows={8}
              className="font-mono text-xs"
              placeholder={"employee_code,type,amount,taxable,note"}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                className="size-4"
                checked={allowDuplicates}
                onChange={(e) => setAllowDuplicates(e.target.checked)}
              />
              {t("allowDuplicates")}
            </label>
            <p className="text-xs text-muted-foreground">{t("allowDuplicatesHint")}</p>
            {problems.length > 0 && (
              <ul className="max-h-40 space-y-1 overflow-auto text-sm text-destructive">
                {problems.map((p) => (
                  <li key={p.row}>
                    {t("rowError", { row: p.row, code: p.code })} {p.messages.join(" ")}
                  </li>
                ))}
              </ul>
            )}
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>
              {c("cancel")}
            </Button>
            <Button type="button" onClick={submit} disabled={busy || text.trim() === "" || !/^\d{4}-\d{2}$/.test(month)}>
              {t("submit")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}