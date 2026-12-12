"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { savedMemoryEventSchema } from "@strategist/shared/generated/zod/savedMemoryEventSchema";

import { deleteMemory } from "@/lib/api/memories";
import { toUserMessage } from "@/lib/api/errors";
import { MEMORY_KIND_LABELS } from "@/lib/memoryKinds";
import { useMemoryFocusStore } from "@/state/useMemoryFocusStore";

import { StalePartNotice } from "../StalePartNotice";
import { isCurrentWire } from "../currentWire";
import { useReadOnlyThread } from "../../readOnlyThread";

const ACTION_LABELS = {
  saved: "Saved to memory",
  updated: "Updated memory",
  forgotten: "Removed from memory",
} as const;

export function DataMemorySaved({ data }: { data: unknown }) {
  const qc = useQueryClient();
  const readOnly = useReadOnlyThread();
  const focusMemory = useMemoryFocusStore((s) => s.focusMemory);
  const [undone, setUndone] = useState(false);

  const valid = isCurrentWire(savedMemoryEventSchema, data) ? data : null;

  const undoMutation = useMutation({
    mutationFn: async () => {
      if (!valid) return;
      await deleteMemory(valid.key, valid.kind);
    },
    onSuccess: () => {
      setUndone(true);
      void qc.invalidateQueries({ queryKey: ["memories"] });
    },
  });

  if (!valid) {
    return <StalePartNotice subject="Memory update" />;
  }

  const label = undone ? "Removed from memory" : ACTION_LABELS[valid.action];
  const canAct = !readOnly && valid.action !== "forgotten";

  return (
    <div
      data-testid="data-memory-saved"
      className="flex flex-col gap-1.5 rounded-lg border border-border/70 bg-muted/30 px-3 py-2 text-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <span className="font-medium text-foreground">{label}</span>
          <span className="rounded bg-background px-1.5 py-0.5 text-[11px] text-muted-foreground">
            {MEMORY_KIND_LABELS[valid.kind].one}
          </span>
        </div>
        {canAct && (
          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              disabled={undoMutation.isPending || undone}
              onClick={() => undoMutation.mutate()}
              className="rounded px-1.5 py-0.5 text-[11px] font-medium text-muted-foreground hover:bg-muted hover:text-foreground disabled:cursor-not-allowed disabled:opacity-50"
            >
              {undoMutation.isPending ? "Undoing..." : undone ? "Undone" : "Undo"}
            </button>
            {!undone && (
              <button
                type="button"
                onClick={() => focusMemory(valid.key, valid.kind)}
                className="rounded px-1.5 py-0.5 text-[11px] font-medium text-primary hover:underline"
              >
                Manage
              </button>
            )}
          </div>
        )}
      </div>
      <div className="min-w-0">
        <p className="truncate font-medium text-foreground" title={valid.name}>
          {valid.name}
        </p>
        {valid.summary.length > 0 && (
          <p className="text-muted-foreground">{valid.summary}</p>
        )}
      </div>
      {undoMutation.error != null && (
        <p role="alert" className="text-destructive">
          {toUserMessage(undoMutation.error)}
        </p>
      )}
    </div>
  );
}
