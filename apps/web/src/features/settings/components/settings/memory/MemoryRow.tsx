"use client";

import Link from "next/link";
import { ExternalLink, Trash2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { MemoryItem } from "@strategist/shared";
import { siteShortName } from "@strategist/shared";

import { MEMORY_KIND_LABELS } from "@/lib/memoryKinds";
import { chatUrl } from "@/lib/routes";
import { useSettingsModalStore } from "@/state/useSettingsModalStore";

interface MemoryRowProps {
  item: MemoryItem;
  focused?: boolean;
  showKind?: boolean;
  onEdit: (item: MemoryItem) => void;
  onDelete: (item: MemoryItem) => void;
  onToggleAutoRetrieve: (item: MemoryItem, next: boolean) => void;
}

const DATE_FORMAT = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
});

function formatDate(iso: string): string | null {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return null;
  return DATE_FORMAT.format(parsed);
}

export function MemoryRow({
  item,
  focused = false,
  showKind = false,
  onEdit,
  onDelete,
  onToggleAutoRetrieve,
}: MemoryRowProps) {
  const v = item.value;
  const closeSettings = useSettingsModalStore((s) => s.close);
  const autoRetrieve = v.autoRetrieve ?? true;
  const tags = v.tags ?? [];
  const siteLabel =
    v.siteId !== undefined && v.siteId !== null && v.siteId !== ""
      ? siteShortName(v.siteId)
      : "All sites";
  const createdLabel = formatDate(v.createdAt);

  return (
    <div
      className={
        focused
          ? "group flex items-start justify-between gap-3 rounded-lg border border-primary/50 bg-primary/5 px-3 py-2.5 transition-colors"
          : "group flex items-start justify-between gap-3 rounded-lg border border-border bg-card px-3 py-2.5 transition-colors hover:bg-muted/40"
      }
    >
      <div className="min-w-0 flex-1">
        <button
          type="button"
          onClick={() => onEdit(item)}
          data-testid="memory-row-body"
          aria-current={focused ? "true" : undefined}
          className="w-full text-left"
        >
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-sm font-medium text-foreground">{v.name}</span>
            {showKind && (
              <Badge
                variant="secondary"
                className="rounded px-1.5 py-0 text-[0.625rem] text-primary"
              >
                {MEMORY_KIND_LABELS[v.kind].one}
              </Badge>
            )}
            <Badge
              variant="secondary"
              className="rounded px-1.5 py-0 text-[0.625rem] font-normal text-muted-foreground"
            >
              {siteLabel}
            </Badge>
            {createdLabel !== null && (
              <span className="text-[0.625rem] text-muted-foreground">
                {createdLabel}
              </span>
            )}
          </div>
          <p className="mt-0.5 line-clamp-2 text-xs text-muted-foreground">
            {v.summary}
          </p>
          {tags.length > 0 && (
            <div className="mt-1.5 flex flex-wrap gap-1">
              {tags.map((t) => (
                <Badge
                  key={t}
                  variant="outline"
                  className="rounded px-1.5 py-0 text-[0.625rem] font-normal text-muted-foreground"
                >
                  {t}
                </Badge>
              ))}
            </div>
          )}
        </button>
        {v.sourceConversationId != null && (
          <Link
            href={chatUrl(v.sourceConversationId)}
            onClick={closeSettings}
            className="mt-1 inline-flex items-center gap-1 text-[0.6875rem] font-medium text-primary hover:underline"
          >
            <span>Open conversation</span>
            <ExternalLink className="size-3" />
          </Link>
        )}
      </div>

      <div className="flex shrink-0 items-center gap-1.5 pt-0.5">
        <Button
          type="button"
          variant="outline"
          size="xs"
          aria-pressed={autoRetrieve}
          aria-label={`Toggle auto-retrieve for ${v.name}`}
          onClick={() => onToggleAutoRetrieve(item, !autoRetrieve)}
          className={
            autoRetrieve
              ? "rounded-full border-success/30 bg-success/10 text-[0.6875rem] text-success hover:bg-success/15 hover:text-success"
              : "rounded-full text-[0.6875rem] text-muted-foreground hover:text-foreground"
          }
        >
          {autoRetrieve ? "Active" : "Paused"}
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="icon-xs"
          aria-label={`Delete ${v.name}`}
          onClick={() => onDelete(item)}
          className="text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
        >
          <Trash2 className="h-3.5 w-3.5" />
        </Button>
      </div>
    </div>
  );
}
