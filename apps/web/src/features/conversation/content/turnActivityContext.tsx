"use client";

import { createContext, useContext, type ReactNode } from "react";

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
  let hasWork = false;
  let hasThought = false;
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
      hasThought = true;
    } else if (
      type === "data-work-lines" &&
      data !== null &&
      typeof data === "object" &&
      "lines" in data
    ) {
      const lines = (data as { lines?: unknown }).lines;
      if (Array.isArray(lines) && lines.length > 0) hasWork = true;
    }
  }

  return {
    hasTrace: hasWork || hasThought,
    hasReply,
    label: "Show reasoning and actions",
  };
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
    <div hidden aria-hidden="true" inert>
      {children}
    </div>
  );
}
