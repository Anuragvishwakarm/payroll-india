import type { FieldValues, Path, UseFormReturn } from "react-hook-form";
import { toast } from "sonner";
import { ApiError, describeError } from "@/lib/errors";

/** Server field errors go under their field; everything else becomes a toast. */
export function handleSaveError<T extends FieldValues>(form: UseFormReturn<T>, e: unknown) {
  if (!(e instanceof ApiError)) {
    toast.error(describeError(e));
    return;
  }
  const known = Object.keys(form.getValues());
  const general = [...e.messages];
  for (const [name, message] of Object.entries(e.fields)) {
    if (known.includes(name)) form.setError(name as Path<T>, { message });
    else general.push(`${name}: ${message}`);
  }
  if (general.length > 0) toast.error(general.join(" "));
}

/** zod errors show translated text; server errors show their own message. */
export function fieldError(
  err: { type?: string; message?: string } | undefined,
  requiredText: string,
  invalidText?: string,
): string | undefined {
  if (!err) return undefined;
  if (err.type === "too_small") return requiredText;
  if (err.type === "invalid_format" && invalidText) return invalidText;
  return err.message;
}