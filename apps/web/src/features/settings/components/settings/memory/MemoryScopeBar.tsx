"use client";

import { Plus } from "lucide-react";

import { siteShortName } from "@strategist/shared";

interface MemoryScopeBarProps {
  siteId?: string | undefined;
  siteScope: "all" | "current";
  onSiteScopeChange: (scope: "all" | "current") => void;
  onAddMemory: () => void;
}

export function MemoryScopeBar({
  siteId,
  siteScope,
  onSiteScopeChange,
  onAddMemory,
}: MemoryScopeBarProps) {
  const hasSiteId = siteId !== undefined && siteId !== "";
  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div className="flex items-center gap-2">
        {hasSiteId && (
          <div
            role="group"
            aria-label="Filter memories by site"
            className="inline-flex rounded-md border border-border bg-muted/40 p-0.5 text-xs"
          >
            <button
              type="button"
              aria-pressed={siteScope === "all"}
              onClick={() => onSiteScopeChange("all")}
              className={
                siteScope === "all"
                  ? "rounded bg-background px-2 py-1 font-medium text-foreground shadow-xs"
                  : "rounded px-2 py-1 text-muted-foreground hover:text-foreground"
              }
            >
              All sites
            </button>
            <button
              type="button"
              aria-pressed={siteScope === "current"}
              onClick={() => onSiteScopeChange("current")}
              className={
                siteScope === "current"
                  ? "rounded bg-background px-2 py-1 font-medium text-foreground shadow-xs"
                  : "rounded px-2 py-1 text-muted-foreground hover:text-foreground"
              }
            >
              {siteShortName(siteId)}
            </button>
          </div>
        )}
      </div>
      <button
        type="button"
        onClick={onAddMemory}
        className="inline-flex items-center gap-1 rounded-md border border-border bg-background px-2.5 py-1 text-xs font-medium hover:bg-muted"
      >
        <Plus className="size-3.5" />
        Add memory
      </button>
    </div>
  );
}
