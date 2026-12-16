"use client";

import type { ReactElement } from "react";
import type { ReadFact, MembershipFact } from "@strategist/shared";

import { ExhibitTable } from "@/features/conversation/thread/ExhibitTable";

import { RecordLink, Titled } from "./FactsRecords";

interface MergedMembershipRow {
  label: string;
  held: string[];
  notHeld: string[];
  unread: string[];
  pages: Map<string, string>;
}

function mergeMemberships(
  memberships: readonly MembershipFact[],
): MergedMembershipRow[] {
  const byLabel = new Map<
    string,
    {
      label: string;
      held: Set<string>;
      unread: Set<string>;
      asked: Set<string>;
      pages: Map<string, string>;
    }
  >();

  for (const fact of memberships) {
    const label = fact.searchLabel;
    let group = byLabel.get(label);
    if (group === undefined) {
      group = {
        label,
        held: new Set<string>(),
        unread: new Set<string>(),
        asked: new Set<string>(),
        pages: new Map<string, string>(),
      };
      byLabel.set(label, group);
    }
    for (const record of fact.records ?? []) {
      group.asked.add(record.recordId);
      group.pages.set(record.recordId, record.url);
    }
    for (const id of fact.held ?? []) {
      group.held.add(id);
      group.unread.delete(id);
    }
    for (const id of fact.unread ?? []) {
      if (!group.held.has(id)) group.unread.add(id);
    }
  }

  return [...byLabel.values()].map((group) => {
    const notHeld = [...group.asked].filter(
      (id) => !group.held.has(id) && !group.unread.has(id),
    );
    return {
      label: group.label,
      held: [...group.held],
      notHeld,
      unread: [...group.unread],
      pages: group.pages,
    };
  });
}

function LinkedIdList({
  ids,
  pages,
}: {
  ids: readonly string[];
  pages: ReadonlyMap<string, string>;
}): ReactElement {
  if (ids.length === 0) {
    return <span className="text-muted-foreground">None</span>;
  }
  return (
    <div className="flex flex-wrap gap-x-2 gap-y-0.5 text-xs">
      {ids.map((id) => {
        const url = pages.get(id);
        return url === undefined ? (
          <span key={id}>{id}</span>
        ) : (
          <RecordLink key={id} url={url} text={id} />
        );
      })}
    </div>
  );
}

export function MembershipFacts({
  memberships,
}: {
  memberships: readonly MembershipFact[];
}): ReactElement | null {
  const rows = mergeMemberships(memberships);
  if (rows.length === 0) return null;
  const showNotChecked = rows.some((row) => row.unread.length > 0);
  const columns = [
    { head: "Step" },
    { head: "In step" },
    { head: "Not in step" },
    ...(showNotChecked ? [{ head: "Not checked" }] : []),
  ];
  return (
    <Titled title="Step membership checks" testId="facts-membership">
      <ExhibitTable
        columns={columns}
        rows={rows.map((row) => ({
          key: row.label,
          testId: "facts-membership-row",
          cells: [
            <span key="step" className="text-xs font-medium text-foreground">
              {row.label}
            </span>,
            <LinkedIdList key="held" ids={row.held} pages={row.pages} />,
            <LinkedIdList key="notHeld" ids={row.notHeld} pages={row.pages} />,
            ...(showNotChecked
              ? [<LinkedIdList key="unread" ids={row.unread} pages={row.pages} />]
              : []),
          ],
        }))}
      />
    </Titled>
  );
}

export function ReadFacts({ reads }: { reads: readonly ReadFact[] }): ReactElement[] {
  return reads.map((read, index) => (
    <Titled
      key={`${read.title}-${String(index)}`}
      title={
        read.record == null ? (
          read.title
        ) : (
          <RecordLink url={read.record.url} text={read.title} />
        )
      }
      testId="facts-read"
    >
      <ul>
        {(read.rows ?? []).map((row, rowIndex) => (
          <li
            key={`${row.label}-${String(rowIndex)}`}
            data-testid="facts-read-row"
            className="text-xs"
          >
            <span className="text-muted-foreground">{row.label}: </span>
            {row.value}
          </li>
        ))}
      </ul>
    </Titled>
  ));
}

export function CountFacts({ rows }: { rows: readonly string[] }): ReactElement | null {
  if (rows.length === 0) return null;
  return (
    <ul className="mt-2 text-xs">
      {rows.map((row, index) => (
        <li key={`${row}-${String(index)}`} data-testid="facts-count">
          {row}
        </li>
      ))}
    </ul>
  );
}
