import type { MemoryItem, MemoryKind } from "@strategist/shared";

export const SECTION_LIST_KEY: Record<
  MemoryKind,
  "geneSetNotes" | "strategies" | "preferences" | "knowledge" | "cases"
> = {
  gene_set_note: "geneSetNotes",
  strategy: "strategies",
  preference: "preferences",
  knowledge: "knowledge",
  case: "cases",
};

export interface ExtraPagesState {
  scope: string;
  pages: Partial<Record<MemoryKind, MemoryItem[]>>;
  hasMore: Partial<Record<MemoryKind, boolean>>;
}

export interface OpenOverrideState {
  focusKey: string;
  map: Partial<Record<MemoryKind, boolean>>;
}

export function dedupeByKey(base: MemoryItem[], extra: MemoryItem[]): MemoryItem[] {
  if (extra.length === 0) return base;
  const seen = new Set(base.map((item) => item.key));
  const merged = [...base];
  for (const item of extra) {
    if (!seen.has(item.key)) {
      seen.add(item.key);
      merged.push(item);
    }
  }
  return merged;
}
