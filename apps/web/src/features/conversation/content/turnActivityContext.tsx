"use client";

import { createContext, useContext, type ReactNode } from "react";

import { countNoun } from "@/lib/utils/countNoun";

import { protocolPart, type StructuralPart } from "../parts";

export interface TurnActivityState {
  collapsed: boolean;
}

const TurnActivityContext = createContext<TurnActivityState>({ collapsed: false });

export const TurnActivityProvider = TurnActivityContext.Provider;

export function useTurnActivityCollapsed(): boolean {
  return useContext(TurnActivityContext).collapsed;
}

export interface TurnActivitySummary {
  hasTrace: boolean;
  hasReply: boolean;
  label: string;
}

export function summarizeTurnActivity(
  content: readonly StructuralPart[],
): TurnActivitySummary {
  let workCount = 0;
  let thoughtCount = 0;
  let hasReply = false;

  for (const part of content) {
    const { type, data } = protocolPart(part);
    if (
      type === "text" &&
      "text" in part &&
      typeof part.text === "string" &&
      part.text.trim() !== ""
    ) {
      hasReply = true;
    } else if (
      type === "reasoning" &&
      "text" in part &&
      typeof part.text === "string" &&
      part.text.trim() !== ""
    ) {
      thoughtCount += 1;
    } else if (
      type === "data-work-lines" &&
      data !== null &&
      typeof data === "object" &&
      "lines" in data
    ) {
      const lines = (data as { lines?: unknown }).lines;
      if (Array.isArray(lines)) workCount += lines.length;
    }
  }

  const hasTrace = workCount > 0 || thoughtCount > 0;
  const segments: string[] = [];
  if (workCount > 0) segments.push(`${workCount} ${countNoun("action", workCount)}`);
  if (thoughtCount > 0) {
    segments.push(`${thoughtCount} ${countNoun("note", thoughtCount)}`);
  }
  const label = segments.length > 0 ? `Activity · ${segments.join(" · ")}` : "Activity";
  return { hasTrace, hasReply, label };
}

export function CollapsibleTraceItem({
  collapsed,
  children,
}: {
  collapsed: boolean;
  children: ReactNode;
}) {
  if (!collapsed) return <>{children}</>;
  return (
    <div
      aria-hidden="true"
      inert
      className="grid grid-rows-[0fr] overflow-hidden opacity-0"
    >
      <div className="min-h-0 overflow-hidden">{children}</div>
    </div>
  );
}
