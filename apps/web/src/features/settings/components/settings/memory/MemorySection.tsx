"use client";

import { useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";

import type { MemoryItem } from "@strategist/shared";

import { MemoryRow } from "./MemoryRow";

interface MemorySectionProps {
  title: string;
  items: MemoryItem[];
  defaultOpen?: boolean;
  isOpen?: boolean;
  onToggle?: () => void;
  focusedKey?: string | undefined;
  hasMore?: boolean;
  isLoadingMore?: boolean;
  onLoadMore?: () => void;
  onEdit: (item: MemoryItem) => void;
  onDelete: (item: MemoryItem) => void;
  onToggleAutoRetrieve: (item: MemoryItem, next: boolean) => void;
}

export function MemorySection({
  title,
  items,
  defaultOpen = false,
  isOpen,
  onToggle,
  focusedKey,
  hasMore = false,
  isLoadingMore = false,
  onLoadMore,
  onEdit,
  onDelete,
  onToggleAutoRetrieve,
}: MemorySectionProps) {
  const [localOpen, setLocalOpen] = useState(defaultOpen);
  const expanded = isOpen ?? localOpen;

  const handleToggle = () => {
    if (onToggle) {
      onToggle();
      return;
    }
    setLocalOpen((prev) => !prev);
  };

  return (
    <div className="rounded-lg border border-border">
      <button
        type="button"
        onClick={handleToggle}
        aria-expanded={expanded}
        className="flex w-full items-center justify-between px-3 py-2 text-left text-sm font-medium hover:bg-muted/40"
      >
        <span className="flex items-center gap-1.5">
          {expanded ? (
            <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5 text-muted-foreground" />
          )}
          {title}
        </span>
        <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">
          {items.length}
        </span>
      </button>

      {expanded && (
        <div className="space-y-1.5 border-t border-border p-2.5">
          {items.length === 0 ? (
            <p className="px-1 py-2 text-xs text-muted-foreground">No items.</p>
          ) : (
            items.map((item) => (
              <MemoryRow
                key={item.key}
                item={item}
                focused={focusedKey === item.key}
                onEdit={onEdit}
                onDelete={onDelete}
                onToggleAutoRetrieve={onToggleAutoRetrieve}
              />
            ))
          )}
          {hasMore && onLoadMore && (
            <button
              type="button"
              disabled={isLoadingMore}
              onClick={onLoadMore}
              className="w-full rounded-md border border-border py-1.5 text-xs text-muted-foreground hover:bg-muted/50 hover:text-foreground disabled:opacity-50"
            >
              {isLoadingMore ? "Loading..." : `Load more ${title.toLowerCase()}`}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
