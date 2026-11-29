"use client";

import { useState } from "react";
import { useSuspenseQuery } from "@tanstack/react-query";
import { Bookmark } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { listStrategiesQueryOptions } from "@strategist/shared/generated/hooks/useListStrategies";
import type { ConversationResponse } from "@strategist/shared/generated/types/ConversationResponse";
import { QueryBoundary } from "@/lib/components/QueryBoundary";
import { cn } from "@/lib/utils/cn";
import { useSessionStore } from "@/state/useSessionStore";

import { insertSavedMessage } from "./insertSavedMessage";

interface InsertSavedDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  conversationId: string;
  siteId: string;
  targetStepName: string | null;
}

export function InsertSavedDialog(props: InsertSavedDialogProps) {
  return (
    <Dialog open={props.open} onOpenChange={props.onOpenChange}>
      <DialogContent data-testid="insert-saved-dialog" className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Insert saved strategy</DialogTitle>
          <DialogDescription>
            {props.targetStepName === null
              ? "Pick a saved strategy from your library to start this strategy from."
              : `Pick a saved strategy from your library to combine with "${props.targetStepName}".`}
          </DialogDescription>
        </DialogHeader>
        <QueryBoundary>
          <InsertSavedDialogBody {...props} />
        </QueryBoundary>
      </DialogContent>
    </Dialog>
  );
}

function InsertSavedDialogBody({
  conversationId,
  siteId,
  targetStepName,
  onOpenChange,
}: InsertSavedDialogProps) {
  const { data: convs } = useSuspenseQuery(listStrategiesQueryOptions({ siteId }));
  const submit = useSessionStore((s) => s.setPendingUserSubmission);
  const saved = convs
    .filter(
      (c) => c.isSaved === true && c.wdkStrategyId != null && c.id !== conversationId,
    )
    .sort((a, b) => a.name.localeCompare(b.name));

  const [filter, setFilter] = useState("");
  const [picked, setPicked] = useState<ConversationResponse | null>(null);

  const filtered =
    filter.trim() === ""
      ? saved
      : saved.filter((c) => c.name.toLowerCase().includes(filter.trim().toLowerCase()));

  return (
    <div className="space-y-3">
      <input
        type="text"
        value={filter}
        onChange={(e) => setFilter(e.target.value)}
        placeholder="Filter saved strategies..."
        className="h-8 w-full rounded-md border border-input bg-transparent px-3 text-sm outline-none focus:ring-2 focus:ring-ring"
      />
      <div className="max-h-72 overflow-auto rounded-md border border-border">
        {filtered.length === 0 ? (
          <p className="p-4 text-center text-sm text-muted-foreground">
            No saved strategies yet - save one from a step&apos;s &ldquo;Save as
            reusable&rdquo; menu first.
          </p>
        ) : (
          <ul className="divide-y divide-border">
            {filtered.map((c) => (
              <li key={c.id}>
                <button
                  type="button"
                  onClick={() => setPicked(c)}
                  className={cn(
                    "flex w-full items-start gap-2 px-3 py-2 text-left hover:bg-muted/50",
                    picked?.id === c.id && "bg-primary/10",
                  )}
                  data-testid={`insert-saved-pick-${c.wdkStrategyId}`}
                >
                  <Bookmark
                    className="mt-0.5 size-3 shrink-0 text-primary"
                    aria-hidden
                  />
                  <span className="flex-1">
                    <span className="block text-sm font-medium">{c.name}</span>
                    <span className="block text-xs text-muted-foreground">
                      {c.stepCount ?? 0} {(c.stepCount ?? 0) === 1 ? "step" : "steps"}
                    </span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
      <DialogFooter>
        <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
          Cancel
        </Button>
        <Button
          type="button"
          onClick={() => {
            if (picked === null) return;
            submit({
              conversationId,
              content: insertSavedMessage(picked.name, targetStepName),
            });
            onOpenChange(false);
          }}
          disabled={picked === null}
          data-testid="insert-saved-confirm"
        >
          Insert
        </Button>
      </DialogFooter>
    </div>
  );
}
