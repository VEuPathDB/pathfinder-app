"use client";

import { useAuiState } from "@assistant-ui/react";
import {
  siteShortName,
  type ChangeKind,
  type ChangeRow,
  type KnownDataPartKind,
  type Step,
  type StepMark,
  type StrategyChange,
} from "@strategist/shared";
import { strategyChangeSchema } from "@strategist/shared/generated/zod/strategyChangeSchema";
import { ChevronDown } from "lucide-react";
import { useState, type ReactElement } from "react";

import { ChangeShape } from "@/features/strategy/graph/components/ChangeShape";
import { CompactTreeRow } from "@/features/strategy/graph/components/CompactTree";
import { buildStrategyTree } from "@/features/strategy/graph/utils/compactLayout";
import { cn } from "@/lib/utils/cn";
import { useSessionStore } from "@/state/useSessionStore";

import { protocolPart, type StructuralPart } from "../../parts";
import { VouchedLinks, vouchedLinksOf } from "../vouchedLinks";
import { GeneMovesRow } from "./GeneMoves";
import { lastPreview } from "./GenePreview";

const STRATEGY_CHANGE_KIND: KnownDataPartKind = "data-strategy-change";
const NO_PRIVATE_STEPS: ReadonlySet<string> = new Set();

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

function steps(change: StrategyChange): Step[] {
  return change.steps ?? [];
}

function marksOf(change: StrategyChange): ReadonlyMap<string, StepMark> {
  return new Map((change.steps ?? []).map((step) => [step.id, step.mark]));
}

function stepCount(count: number): string {
  return count === 1 ? "1 step" : `${count} steps`;
}

function counts(change: StrategyChange): string {
  const after = change.countAfter;
  const before = change.countBefore;
  const shownAfter = after == null ? "..." : after.toLocaleString();
  const moved =
    before == null ? shownAfter : `${before.toLocaleString()} -> ${shownAfter}`;
  return `${stepCount(change.stepCount ?? 0)} · ${moved}`;
}

function Headline({ change }: { change: StrategyChange }) {
  return (
    <span className="min-w-0 flex-1 truncate">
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
    <li data-testid="strategy-change-row" className="flex gap-1.5 text-xs">
      <span aria-hidden className={cn("w-3 font-mono", KIND_COLOR[row.kind])}>
        {KIND_SIGN[row.kind]}
      </span>
      <span>
        <span className={KIND_COLOR[row.kind]}>{row.verb}</span>
        {` ${row.text}`}
      </span>
    </li>
  );
}

function Opened({ change }: { change: StrategyChange }) {
  const tree = buildStrategyTree(steps(change), change.rootStepId ?? null);
  const marks = marksOf(change);
  return (
    <div
      data-testid="strategy-change-opened"
      className="flex flex-col gap-3 px-3 pb-3 pt-1"
    >
      <ul className="flex flex-col gap-1">
        {change.rows.map((row, index) => (
          <Row key={`${row.kind}-${row.step}-${index}`} row={row} />
        ))}
      </ul>
      <GeneMovesRow change={change} />
      {tree.length > 0 && (
        <ol className="flex max-h-80 flex-col gap-1 overflow-y-auto">
          {tree.map((node) => (
            <CompactTreeRow
              key={node.step.id}
              node={node}
              allSteps={steps(change)}
              privateStepIds={NO_PRIVATE_STEPS}
              marks={marks}
            />
          ))}
        </ol>
      )}
    </div>
  );
}

interface SiteLink {
  href: string;
  siteId: string;
}

export function StrategyChangeLine({
  change,
  now,
  site,
}: {
  change: StrategyChange;
  now: boolean;
  site: SiteLink | null;
}): ReactElement {
  const [open, setOpen] = useState(false);
  return (
    <section
      data-testid="strategy-change-line"
      className={cn(
        "mt-3 flex flex-col overflow-hidden rounded-lg border bg-card text-[13px] text-muted-foreground",
        now ? "border-border" : "border-border/60",
      )}
    >
      <div className="flex min-h-11 items-center gap-2 px-3">
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="flex min-w-0 flex-1 items-center gap-3 py-2 text-left"
        >
          <ChangeShape
            steps={steps(change)}
            rootStepId={change.rootStepId ?? null}
            marks={marksOf(change)}
          />
          <Headline change={change} />
          <span className="shrink-0 font-mono text-xs">{counts(change)}</span>
          {now && (
            <span className="shrink-0 rounded-full bg-primary/10 px-2 py-0.5 text-[11px] font-semibold text-primary">
              now
            </span>
          )}
          <ChevronDown
            aria-hidden
            className={cn(
              "size-3.5 shrink-0 transition-transform",
              open && "rotate-180",
            )}
          />
        </button>
        {site !== null && (
          <a
            href={site.href}
            target="_blank"
            rel="noreferrer"
            className="shrink-0 text-xs font-medium text-primary underline-offset-2 hover:underline"
          >
            {`Open on ${siteShortName(site.siteId)}`}
          </a>
        )}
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
  const siteId = useSessionStore((s) => s.selectedSite);
  const change = lastChange(content);
  if (change === null) return null;
  const now = latest === change.revisionId;
  const preview = now ? lastPreview(content) : null;
  return (
    <VouchedLinks value={vouchedLinksOf(content)}>
      <StrategyChangeLine
        change={change}
        now={now}
        site={preview === null ? null : { href: preview.url, siteId }}
      />
    </VouchedLinks>
  );
}
