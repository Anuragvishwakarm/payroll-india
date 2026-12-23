"use client";

import { useState } from "react";
import { toast } from "sonner";
import { useTranslations } from "next-intl";
import { useQueryClient } from "@tanstack/react-query";
import { Download, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";

// Reads comma-separated text (a CSV file) or tab-separated text (pasted from Excel).
export function parseTable(raw: string): string[][] {
  const text = raw.replace(/^\uFEFF/, "");
  const first = text.split(/\r?\n/, 1)[0] ?? "";
  const sep = first.includes("\t") ? "\t" : ",";
  const out: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"') {
        if (text[i + 1] === '"') {
          cell += '"';
          i++;
        } else quoted = false;
      } else cell += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === sep) {
      row.push(cell);
      cell = "";
    } else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && text[i + 1] === "\n") i++;
      row.push(cell);
      cell = "";
      out.push(row);
      row = [];
    } else cell += ch;
  }
  row.push(cell);
  out.push(row);
  return out.filter((r) => r.some((x) => x.trim() !== ""));
}

const COLUMNS = ["employee_code", "lop_days", "overtime_hours", "remarks"];

export function BulkUpload({ month, monthLabel }: { month: string; monthLabel: string }) {
  const t = useTranslations("attendance.bulk");
  const c = useTranslations("common");
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [problems, setProblems] = useState<{ row: number; code: string; messages: string[] }[]>([]);

  function reset() {
    setText("");
    setProblems([]);
  }

  async function loadFile(file: File | undefined) {
    if (!file) return;
    setText(await file.text());
    setProblems([]);
  }

  function downloadTemplate() {
    const csv = "employee_code,lop_days,overtime_hours,remarks\r\nE001,0,0,\r\nE002,2,4.5,Sick leave\r\n";
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "attendance-template.csv";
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
    const codeAt = header.indexOf("employee_code");
    if (codeAt < 0) {
      toast.error(t("needCode"));
      return;
    }
    const rows = table.slice(1).map((cells) => {
      const row: Record<string, string> = {};
      COLUMNS.forEach((name) => {
        const at = header.indexOf(name);
        const value = at >= 0 ? (cells[at] ?? "").trim() : "";
        if (value !== "" || name === "employee_code") row[name] = value; // empty values use the backend default
      });
      return row;
    });

    setBusy(true);
    setProblems([]);
    try {
      const res = await fetch("/api/proxy/attendance/monthly/bulk", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ month, rows }),
      });
      if (res.status === 401) {
        window.location.href = "/login";
        return;
      }
      const body = (await res.json().catch(() => null)) as Record<string, unknown> | null;
      if (res.ok) {
        toast.success(t("done", { count: Number(body?.saved ?? rows.length) }));
        qc.invalidateQueries({ queryKey: ["attendance/monthly"] });
        setOpen(false);
        reset();
      } else if (body && body.errors && typeof body.errors === "object") {
        const found = Object.entries(body.errors as Record<string, string[]>)
          .map(([n, messages]) => ({
            row: Number(n),
            code: rows[Number(n) - 1]?.employee_code ?? "",
            messages,
          }))
          .sort((a, b) => a.row - b.row);
        setProblems(found);
        toast.error(t("rejected"));
      } else {
        toast.error(typeof body?.detail === "string" ? body.detail : t("failed"));
      }
    } catch {
      toast.error(t("failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
        <Upload className="size-4" />
        {t("button")}
      </Button>
      <Dialog open={open} onOpenChange={(o) => { setOpen(o); if (!o) reset(); }}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>{t("title", { month: monthLabel })}</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <p className="text-xs text-muted-foreground">{t("hint")}</p>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="file"
                accept=".csv,.txt"
                className="text-sm"
                onChange={(e) => loadFile(e.target.files?.[0])}
              />
              <Button type="button" variant="ghost" size="sm" onClick={downloadTemplate}>
                <Download className="size-4" />
                {t("template")}
              </Button>
            </div>
            <Textarea
              rows={8}
              className="font-mono text-xs"
              placeholder={"employee_code,lop_days,overtime_hours,remarks"}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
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
            <Button type="button" onClick={submit} disabled={busy || text.trim() === ""}>
              {t("upload")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}