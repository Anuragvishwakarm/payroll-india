"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Me } from "@/lib/types";

export function useMe() {
  return useQuery({
    queryKey: ["me"],
    queryFn: () => api<Me>("auth/me"),
    staleTime: 5 * 60_000,
  });
}

export function displayName(me: Me): string {
  return [me.first_name, me.last_name].filter(Boolean).join(" ") || me.username;
}