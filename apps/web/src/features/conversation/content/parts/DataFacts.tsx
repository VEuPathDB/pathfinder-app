"use client";

import type { ReactElement } from "react";
import { siteShortName } from "@strategist/shared";
import type { StepFact, TurnFacts } from "@strategist/shared";

import { Figure } from "@/features/conversation/thread/Figure";
import {
  ListedTables,
  MoreValueTables,
  OrthologTables,
  RecordsTable,
} from "@/features/conversation/content/parts/FactsRecords";

import { CountFacts, MembershipFacts, ReadFacts } from "./FactsReads";

function Step({ step }: { step: StepFact }): ReactElement {
  const error = step.error ?? "";
  return (
    <li data-testid="facts-step" data-step-name={step.displayName} className="py-1">
      <div className="flex items-baseline justify-between gap-2 text-sm">
        <span data-testid="facts-step-name" className="font-medium">
          {step.displayName}
        </span>
        <span data-testid="facts-step-count" data-count={step.count ?? ""}>
          {step.countText}
        </span>
      </div>
      {step.removalLines.map((line) => (
        <div
          key={line}
          data-testid="facts-step-removal"
          className="text-xs text-muted-foreground"
        >
          {line}
        </div>
      ))}
      {error === "" ? null : (
        <div data-testid="facts-step-error" className="text-xs text-destructive">
          {error}
        </div>
      )}
    </li>
  );
}

function Sentences({
  testId,
  items,
}: {
  testId: string;
  items: { key: string; kind?: string; text: string }[];
}): ReactElement | null {
  if (items.length === 0) return null;
  return (
    <ul className="mt-2 text-xs">
      {items.map((item) => (
        <li key={item.key} data-testid={testId} data-kind={item.kind}>
          {item.text}
        </li>
      ))}
    </ul>
  );
}

export function factsShowAnything(data: TurnFacts): boolean {
  const shown = data.showsStrategy === true;
  const lists = [
    shown ? data.steps : [],
    data.caveats,
    data.saved,
    data.controlResults,
    data.countRows,
    data.sources,
    data.listed,
    data.memberships,
    data.reads,
  ];
  const strategy = shown ? [data.resultText, data.strategyLink] : [];
  const single = [...strategy, data.unsaved];
  return (
    lists.some((items) => (items ?? []).length > 0) ||
    single.some((value) => value != null)
  );
}

/** What the turn holds, rendered in the turn's appendix: the steps with their
 * counts, what the turn read and measured, and what it saved. The reply
 * restates none of it. */
export function DataFacts({ data }: { data: TurnFacts }): ReactElement {
  const shown = data.showsStrategy === true;
  const steps = shown ? (data.steps ?? []) : [];
  const link = shown ? (data.strategyLink ?? null) : null;
  const result = shown ? data.resultText : null;
  const sources = data.sources ?? [];
  return (
    <Figure testId="data-facts" title="Strategy" caption={null}>
      {steps.length === 0 ? null : (
        <ul className="divide-y">
          {steps.map((step) => (
            <Step key={step.stepId} step={step} />
          ))}
        </ul>
      )}
      {result == null ? null : (
        <div
          data-testid="facts-root-count"
          data-count={data.rootCount ?? ""}
          className="mt-1 text-sm font-medium"
        >
          {result}
        </div>
      )}
      {link === null ? null : (
        <a
          data-testid="facts-strategy-link"
          href={link.url}
          target="_blank"
          rel="noreferrer"
          className="mt-2 block text-sm font-medium text-primary underline-offset-2 hover:underline"
        >
          {`Open results on ${siteShortName(link.siteId)}`}
        </a>
      )}
      <Sentences
        testId="facts-caveat"
        items={(data.caveats ?? []).map((caveat) => ({
          key: `${caveat.kind}:${caveat.sentence}`,
          kind: caveat.kind,
          text: caveat.sentence,
        }))}
      />
      <Sentences
        testId="facts-saved-set"
        items={(data.saved ?? []).map((saved) => ({
          key: `${saved.kind}:${saved.name}`,
          kind: saved.kind,
          text: saved.text,
        }))}
      />
      <Sentences
        testId="facts-unsaved-set"
        items={
          data.unsaved == null
            ? []
            : [{ key: "unsaved", kind: "gene_set", text: data.unsaved.sentence }]
        }
      />
      <Sentences
        testId="facts-control-result"
        items={(data.controlResults ?? []).map((result) => ({
          key: result.sentence,
          text: result.sentence,
        }))}
      />
      <CountFacts rows={data.countRows} />
      <RecordsTable title="Records read" sources={sources} testId="facts-source" />
      <ListedTables listed={data.listed ?? []} sources={sources} />
      <OrthologTables sources={sources} />
      <MoreValueTables sources={sources} />
      <MembershipFacts memberships={data.memberships ?? []} />
      <ReadFacts reads={data.reads ?? []} />
    </Figure>
  );
}
