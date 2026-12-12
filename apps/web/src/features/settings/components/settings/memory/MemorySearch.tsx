"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useDebounce } from "use-debounce";
import { Search } from "lucide-react";

import type { MemoryItem } from "@strategist/shared";

import { Input } from "@/components/ui/input";
import { toUserMessage } from "@/lib/api/errors";
import { searchMemories } from "@/lib/api/memories";

import { MemoryRow } from "./MemoryRow";

interface MemorySearchProps {
  siteId?: string | undefined;
  onEdit?: (item: MemoryItem) => void;
  onDelete?: (item: MemoryItem) => void;
  onToggleAutoRetrieve?: (item: MemoryItem, next: boolean) => void;
}

const DEBOUNCE_MS = 300;

const noop = () => {};
const noopToggle = () => {};

export function MemorySearch({
  siteId,
  onEdit,
  onDelete,
  onToggleAutoRetrieve,
}: MemorySearchProps = {}) {
  const [query, setQuery] = useState("");
  const [debouncedQuery] = useDebounce(query, DEBOUNCE_MS);
  const trimmed = debouncedQuery.trim();

  const { data, isFetching, error } = useQuery({
    queryKey: ["memories", "search", trimmed, siteId ?? "all"] as const,
    queryFn: () =>
      siteId !== undefined && siteId !== ""
        ? searchMemories(trimmed, { siteId })
        : searchMemories(trimmed),
    enabled: trimmed.length > 0,
    staleTime: 10_000,
    meta: { shownInline: true },
  });

  const hits = trimmed ? (data?.hits ?? []) : [];

  return (
    <div className="space-y-2">
      <div className="relative">
        <Search className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-muted-foreground" />
        <Input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search memories..."
          aria-label="Search memories"
          className="h-8 pl-8 text-xs"
        />
      </div>

      {trimmed && isFetching && (
        <p className="text-xs text-muted-foreground">Searching...</p>
      )}
      {trimmed && error && (
        <p role="alert" className="text-xs text-destructive">
          Search failed: {toUserMessage(error)}
        </p>
      )}
      {trimmed && !isFetching && !error && hits.length === 0 && (
        <p className="text-xs text-muted-foreground">No memories match.</p>
      )}
      {trimmed && hits.length > 0 && (
        <div className="space-y-1.5 rounded-lg border border-border/60 bg-muted/20 p-2">
          {hits.map((item) => (
            <MemoryRow
              key={`${item.value.kind}:${item.key}`}
              item={item}
              showKind
              onEdit={onEdit ?? noop}
              onDelete={onDelete ?? noop}
              onToggleAutoRetrieve={onToggleAutoRetrieve ?? noopToggle}
            />
          ))}
        </div>
      )}
    </div>
  );
}
