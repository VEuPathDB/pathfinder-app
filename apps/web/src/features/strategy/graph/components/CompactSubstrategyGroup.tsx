"use client";

import { Bookmark, ChevronDown, ChevronRight, Layers } from "lucide-react";
import { useState, type ReactNode } from "react";

import { operatorBadge } from "@/lib/utils/operatorBadge";

const COMBINE_PREPOSITION: Record<string, string> = {
  INTERSECT: "Combine with (both)",
  UNION: "Add genes from",
  MINUS: "Exclude genes in",
  RMINUS: "Subtract previous from",
  COLOCATE: "Near genes in",
  LONLY: "Keep previous only",
  RONLY: "Replace with",
};

export function combinePreposition(operator: string | null | undefined): string {
  const op = operator ?? "";
  return COMBINE_PREPOSITION[op] ?? operatorBadge(op);
}

export function CompactSubstrategyGroup({
  testId,
  isSavedSubstrategy,
  name,
  geneCount,
  children,
}: {
  testId: string;
  isSavedSubstrategy: boolean;
  name: string;
  geneCount?: number | null | undefined;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const Icon = isSavedSubstrategy ? Bookmark : Layers;
  const ToggleIcon = open ? ChevronDown : ChevronRight;
  return (
    <section
      data-testid={testId}
      className="rounded-md border border-dashed border-primary/40 bg-primary/5 p-1.5"
    >
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="flex w-full items-center gap-1.5 rounded px-1 py-0.5 text-left text-xs font-medium text-primary transition-colors hover:bg-primary/10"
      >
        <ToggleIcon className="size-4 shrink-0" strokeWidth={2.5} aria-hidden />
        <Icon className="size-3 shrink-0" aria-hidden />
        <span className="min-w-0 flex-1 truncate font-semibold">{name}</span>
        {typeof geneCount === "number" && (
          <span className="shrink-0 tabular-nums text-xs font-medium text-primary/80">
            {geneCount.toLocaleString()}
          </span>
        )}
      </button>
      {open && <div className="mt-1">{children}</div>}
    </section>
  );
}
