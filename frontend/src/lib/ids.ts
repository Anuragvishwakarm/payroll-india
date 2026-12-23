// Ids are numbers in the API; keep anything else (for example a UUID) as a string.
export const toId = (v: string): number | string => (/^\d+$/.test(v) ? Number(v) : v);