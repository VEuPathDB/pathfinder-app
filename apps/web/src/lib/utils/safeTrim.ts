/** Safely trim a wire/persisted field that may be missing or non-string at runtime. */
export function safeTrim(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}
