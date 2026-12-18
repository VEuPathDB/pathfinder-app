"use client";

import { useAuiState } from "@assistant-ui/react";
import type {
  ChangeKind,
  ChangeRow,
  KnownDataPartKind,
  ResultLine as ResultLineData,
  StrategyChange,
} from "@strategist/shared";
import { strategyChangeSchema } from "@strategist/shared/generated/zod/strategyChangeSchema";
import { ChevronRight, History } from "lucide-react";
import { useState, type ReactElement } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils/cn";
import { useRightRailStore } from "@/state/useRightRailStore";
import { protocolPart, type StructuralPart } from "../../parts";
import { useOptionalChatHelpers } from "../../runtime/chatHelpersContext";
import { VouchedLinks, vouchedLinksOf } from "../vouchedLinks";
import { GeneMovesRow } from "./GeneMoves";
import { lastResultLine, ResultLinks } from "./ResultLine";

const STRATEGY_CHANGE_KIND: KnownDataPartKind = "data-strategy-change";

const KIND_COLOR: Record<ChangeKind, string> = {
  added: "text-success",
  changed: "text-warning",
  removed: "text-destructive",
};

const KIND_SIGN: Record<ChangeKind, string> = {
  added: "+",
  changed: "~",
  removed: "-",
};

export function lastChange(content: readonly StructuralPart[]): StrategyChange | null {
  const last = content
    .filter((each) => protocolPart(each).type === STRATEGY_CHANGE_KIND)
    .at(-1);
  return last === undefined
    ? null
    : (strategyChangeSchema.safeParse(last.data).data ?? null);
}

type ChangeCarrier = { content: readonly StructuralPart[] };

export function latestRevisionId(
  messages: readonly ChangeCarrier[] | undefined,
): number | null {
  for (const message of [...(messages ?? [])].reverse()) {
    const change = lastChange(message.content);
    if (change !== null) return change.revisionId;
  }
  return null;
}

function counts(change: StrategyChange): string {
  return `${change.stepsText} · ${change.countText ?? "..."}`;
}

function compactText(text: string): string {
  const parts = text.split(", ");
  if (parts.length <= 4) return text;
  const hidden = parts.length - 3;
  return `${parts.slice(0, 3).join(", ")} (+${hidden} more)`;
}

function Headline({ change }: { change: StrategyChange }) {
  return (
    <span className="min-w-0 flex-1 truncate font-medium text-foreground">
      {change.headline.map((clause, index) => (
        <span key={`${clause.kind}-${index}`}>
          {index > 0 && ", "}
          <span data-kind={clause.kind} className={KIND_COLOR[clause.kind]}>
            {clause.verb}
          </span>
          {` ${clause.rest}`}
        </span>
      ))}
    </span>
  );
}

function Row({ row }: { row: ChangeRow }) {
  return (
    <li data-testid="strategy-change-row" className="flex gap-1 text-xs">
      <span aria-hidden className={cn("shrink-0 font-mono", KIND_COLOR[row.kind])}>
        {KIND_SIGN[row.kind]}
      </span>
      <span className="min-w-0">
        <span className={KIND_COLOR[row.kind]}>{row.verb}</span>
        {` ${compactText(row.text)}`}
      </span>
    </li>
  );
}

function Opened({ change }: { change: StrategyChange }) {
  return (
    <div
      data-testid="strategy-change-opened"
      className="flex flex-col gap-2.5 bg-background/40 px-3 pb-3 pt-2.5"
    >
      <ul className="flex flex-col gap-1">
        {change.rows.map((row, index) => (
          <Row key={`${row.kind}-${row.step}-${index}`} row={row} />
        ))}
      </ul>
      <GeneMovesRow change={change} />
    </div>
  );
}

export function StrategyChangeLine({
  change,
  now,
  result,
}: {
  change: StrategyChange;
  now: boolean;
  result: ResultLineData | null;
}): ReactElement {
  const [open, setOpen] = useState(false);
  const chat = useOptionalChatHelpers();
  const conversationId = chat?.id ?? null;
  const previewRevision = useRightRailStore((s) => s.previewRevision);
  const openPanelId = useRightRailStore((s) => s.openPanelId);
  const setPreviewRevision = useRightRailStore((s) => s.setPreviewRevision);
  const clearPreviewRevision = useRightRailStore((s) => s.clearPreviewRevision);

  const canPreview = conversationId !== null && (change.steps?.length ?? 0) > 0;
  const isViewing =
    canPreview &&
    previewRevision !== null &&
    previewRevision.conversationId === conversationId &&
    previewRevision.change.revisionId === change.revisionId;

  const togglePreview = (): void => {
    const steps = change.steps ?? [];
    if (conversationId === null || steps.length === 0) return;
    if (isViewing) {
      clearPreviewRevision();
      return;
    }
    openPanelId(conversationId, "strategy", {});
    setPreviewRevision(conversationId, change);
  };

  return (
    <section
      data-testid="strategy-change-line"
      data-count={change.countAfter ?? ""}
      className={cn(
        "mt-3 flex flex-col overflow-hidden rounded-lg border bg-muted/35 text-sm text-foreground",
        now ? "border-border" : "border-border/60",
      )}
    >
      <div className="flex min-h-11 flex-wrap items-center gap-x-2.5 gap-y-1 px-3 py-1.5">
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="flex min-w-0 flex-1 items-center gap-2 py-0.5 text-left"
        >
          <ChevronRight
            aria-hidden
            strokeWidth={2.5}
            className={cn(
              "size-4 shrink-0 text-foreground/75 transition-transform",
              open && "rotate-90",
            )}
          />
          <Headline change={change} />
          <span className="shrink-0 font-mono text-xs text-foreground/80">
            {counts(change)}
          </span>
          {now && (
            <span className="shrink-0 rounded-full bg-primary/10 px-2 py-0.5 text-xs font-semibold text-primary">
              now
            </span>
          )}
        </button>
        <div className="flex shrink-0 items-center gap-2 text-xs">
          {canPreview && (
            <Button
              type="button"
              variant={isViewing ? "secondary" : "ghost"}
              size="xs"
              data-testid="strategy-change-preview"
              aria-pressed={isViewing}
              onClick={togglePreview}
              className="h-6 gap-1 px-1.5 text-xs font-normal text-foreground/75 hover:text-foreground"
            >
              <History className="size-3" aria-hidden />
              <span>{isViewing ? "Viewing" : "Inspect"}</span>
            </Button>
          )}
          {result !== null && <ResultLinks data={result} />}
        </div>
      </div>
      {open && <Opened change={change} />}
    </section>
  );
}

export function hasStrategyChange(content: readonly StructuralPart[]): boolean {
  return lastChange(content) !== null;
}

export function StrategyChangeUnderReply(): ReactElement | null {
  const content = useAuiState((s) => s.message.content);
  const latest = useAuiState((s) => latestRevisionId(s.thread.messages));
  const change = lastChange(content);
  if (change === null) return null;
  const now = latest === change.revisionId;
  return (
    <VouchedLinks value={vouchedLinksOf(content)}>
      <StrategyChangeLine
        change={change}
        now={now}
        result={now ? lastResultLine(content) : null}
      />
    </VouchedLinks>
  );
}
