"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";

export type Choice = { value: string; label: string };

type FieldMeta = { choices?: { value: string | number; display_name: string }[] };
type OptionsResponse = { actions?: Record<string, Record<string, FieldMeta>> };

/**
 * Allowed values of choice fields, read from the API (DRF OPTIONS) so the lists
 * never drift from the backend. Only users who may write get "actions".
 */
export function useChoices(path: string, enabled = true) {
  return useQuery({
    queryKey: ["choices", path],
    enabled,
    staleTime: Infinity,
    queryFn: async () => {
      const data = await api<OptionsResponse>(path, { method: "OPTIONS" });
      const fields = data.actions?.POST ?? data.actions?.PUT ?? {};
      const out: Record<string, Choice[]> = {};
      for (const [name, meta] of Object.entries(fields)) {
        if (meta.choices) {
          out[name] = meta.choices.map((c) => ({
            value: String(c.value),
            label: c.display_name,
          }));
        }
      }
      return out;
    },
  });
}