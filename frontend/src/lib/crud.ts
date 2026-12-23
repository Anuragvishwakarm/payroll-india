"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";

type Id = number | string;

// Lists are plain arrays today; this also accepts a paginated {results: [...]} shape.
function asArray<T>(data: unknown): T[] {
  if (Array.isArray(data)) return data as T[];
  const results = (data as { results?: T[] } | null)?.results;
  return Array.isArray(results) ? results : [];
}

export function useList<T>(path: string) {
  return useQuery({
    queryKey: [path],
    queryFn: () => api<unknown>(path),
    select: (data) => asArray<T>(data),
  });
}

export function useSave<T>(path: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id?: Id; data: Record<string, unknown> }) =>
      id === undefined
        ? api<T>(path, { method: "POST", json: data })
        : api<T>(`${path}/${id}`, { method: "PATCH", json: data }),
    onSuccess: () => qc.invalidateQueries({ queryKey: [path] }),
  });
}

export function useRemove(path: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: Id) => api<void>(`${path}/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: [path] }),
  });
}