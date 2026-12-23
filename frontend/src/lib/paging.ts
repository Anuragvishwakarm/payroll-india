"use client";

import { useEffect, useState } from "react";

/** A page from the API, returned when a list is asked for with ?page= and ?page_size=. */
export type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] };

export const PAGE_SIZES = [25, 50, 100];
export const DEFAULT_PAGE_SIZE = 50;

/** The value after it has stopped changing for `ms`, so a search box does not call the server on every key. */
export function useDebounced<T>(value: T, ms = 300): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return debounced;
}
