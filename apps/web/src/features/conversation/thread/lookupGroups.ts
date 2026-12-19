import type { WorkLine } from "@strategist/shared";
import type { UIMessage } from "ai";

import type { TraceRowView } from "./traceTypes";
import { linesOf, shownStatus, type TurnEnd } from "./workLines";

export const CATALOG_LOOKUP_TOOLS: ReadonlySet<string> = new Set([
  "get_record_types",
  "search_for_searches",
  "get_search_overview",
  "get_parameter_options",
  "lookup_phyletic_codes",
  "write_phyletic_expression",
  "list_columns",
  "search_studies",
  "describe_study",
]);

export type WorkGroupSegment =
  { kind: "line"; line: WorkLine } | { kind: "cluster"; lines: WorkLine[] };

export type CrossPartRun =
  { mode: "normal" } | { mode: "cluster"; lines: WorkLine[] } | { mode: "skip" };

const INTERACTIVE_TOOLS: ReadonlySet<string> = new Set([
  "consult_user",
  "adopt_separating_strategy",
]);

const SILENT_DATA_TYPES: ReadonlySet<string> = new Set([
  "data-tool-summary",
  "data-turn-status",
  "data-lead-usage",
  "data-reply-links",
  "data-task-progress",
  "data-task-completed",
  "data-conversation-title",
  "data-scratchpad-updated",
  "data-user-question-answers",
  "data-research.sources",
]);

export function isCatalogLookupLine(
  line: WorkLine,
  calls: ReadonlyMap<string, TraceRowView>,
  end: TurnEnd,
): boolean {
  const rows = line.callIds.flatMap((id) => calls.get(id) ?? []);
  if (rows.length === 0) return false;
  const status = shownStatus(
    line.status,
    end,
    rows.map((row) => row.toolName),
  );
  if (status !== "ok") return false;
  return rows.every(
    (row) => row.status === "ok" && CATALOG_LOOKUP_TOOLS.has(row.toolName),
  );
}

export function splitWorkLinesWithLookups(
  lines: readonly WorkLine[],
  calls: ReadonlyMap<string, TraceRowView>,
  end: TurnEnd,
  options: { showRaw: boolean },
): WorkGroupSegment[] {
  if (options.showRaw) {
    return lines.map((line) => ({ kind: "line", line }));
  }
  const segments: WorkGroupSegment[] = [];
  let buffer: WorkLine[] = [];

  const flush = (): void => {
    if (buffer.length === 0) return;
    if (buffer.length >= 2) {
      segments.push({ kind: "cluster", lines: buffer });
    } else {
      for (const line of buffer) segments.push({ kind: "line", line });
    }
    buffer = [];
  };

  for (const line of lines) {
    if (isCatalogLookupLine(line, calls, end)) {
      buffer.push(line);
    } else {
      flush();
      segments.push({ kind: "line", line });
    }
  }
  flush();
  return segments;
}

type MessagePart = UIMessage["parts"][number];

function isQuietBetweenWorkParts(part: MessagePart): boolean {
  if (part.type === "step-start") return true;
  if (part.type === "text" || part.type === "reasoning") {
    return typeof part.text !== "string" || part.text.trim() === "";
  }
  if (SILENT_DATA_TYPES.has(part.type)) return true;
  if (part.type.startsWith("tool-")) {
    const toolName = part.type.slice("tool-".length);
    if (INTERACTIVE_TOOLS.has(toolName)) return false;
    const state = "state" in part ? part.state : undefined;
    return state !== "approval-requested";
  }
  return false;
}

function workPartSignature(lines: readonly WorkLine[]): string {
  return lines.map((line) => line.callIds.join(",")).join("|");
}

function partLinesOf(part: MessagePart): WorkLine[] | null {
  if (part.type !== "data-work-lines") return null;
  const parsed = linesOf(part.data);
  return parsed.length > 0 ? parsed : null;
}

export function resolveCrossPartLookupRun(
  parts: readonly MessagePart[],
  targetLines: readonly WorkLine[],
  calls: ReadonlyMap<string, TraceRowView>,
  end: TurnEnd,
  options: { showRaw: boolean },
): CrossPartRun {
  if (options.showRaw || targetLines.length === 0) return { mode: "normal" };
  const signature = workPartSignature(targetLines);
  const targetIndex = parts.findIndex((part) => {
    const parsed = partLinesOf(part);
    return parsed !== null && workPartSignature(parsed) === signature;
  });
  if (targetIndex === -1) return { mode: "normal" };

  const targetPartLines = partLinesOf(parts[targetIndex]!);
  if (
    targetPartLines?.every((line) => isCatalogLookupLine(line, calls, end)) !== true
  ) {
    return { mode: "normal" };
  }

  let runStart = targetIndex;
  for (let i = targetIndex - 1; i >= 0; i -= 1) {
    const prev = parts[i]!;
    const prevLines = partLinesOf(prev);
    if (prevLines !== null) {
      if (!prevLines.every((line) => isCatalogLookupLine(line, calls, end))) break;
      runStart = i;
      continue;
    }
    if (!isQuietBetweenWorkParts(prev)) break;
  }

  const merged: WorkLine[] = [];
  let workPartCount = 0;
  for (let i = runStart; i < parts.length; i += 1) {
    const current = parts[i]!;
    const currentLines = partLinesOf(current);
    if (currentLines !== null) {
      if (!currentLines.every((line) => isCatalogLookupLine(line, calls, end))) break;
      workPartCount += 1;
      merged.push(...currentLines);
      continue;
    }
    if (!isQuietBetweenWorkParts(current)) break;
  }

  if (workPartCount < 2 || merged.length < 2) return { mode: "normal" };
  return targetIndex === runStart
    ? { mode: "cluster", lines: merged }
    : { mode: "skip" };
}
