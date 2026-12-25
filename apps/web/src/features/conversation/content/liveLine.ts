import type { TurnStatusPayload } from "@strategist/shared/generated/types/TurnStatusPayload";
import { turnStatusPayloadSchema } from "@strategist/shared/generated/zod/turnStatusPayloadSchema";

import { protocolPart, type StructuralPart } from "../parts";
import { linesOf } from "../thread/workLines";

export const THINKING_LABEL = "Thinking...";

export interface LivePart extends StructuralPart {
  text?: string;
  status?: { type: string } | undefined;
}

export interface LiveMessage {
  status?: { type: string } | undefined;
  content: readonly LivePart[];
}

interface LiveLine {
  status: string | null;
  thought: boolean;
}

const NO_LINE: LiveLine = { status: null, thought: false };

function turnStatusData(part: StructuralPart): TurnStatusPayload | null {
  const isTurnStatus =
    part.type === "data-turn-status" ||
    (part.type === "data" &&
      (part.name === "turn-status" || part.name === "data-turn-status"));
  if (!isTurnStatus) return null;
  return turnStatusPayloadSchema.safeParse(part.data).data ?? null;
}

function statusLabel(content: readonly LivePart[]): string {
  let depth = 0;
  for (let i = content.length - 1; i >= 0; i -= 1) {
    const part = content[i];
    if (part === undefined || part.type === "text" || part.type === "reasoning") {
      continue;
    }
    const data = turnStatusData(part);
    if (data === null) continue;
    if (data.label.length === 0) {
      depth += 1;
    } else if (depth === 0) {
      return data.label;
    } else {
      depth -= 1;
    }
  }
  return THINKING_LABEL;
}

function streamsLast(content: readonly LivePart[], type: string): boolean {
  const last = content.at(-1);
  if (last?.type !== type) return false;
  return last.status === undefined || last.status.type === "running";
}

function aWorkLineRuns(content: readonly LivePart[]): boolean {
  for (let i = content.length - 1; i >= 0; i -= 1) {
    const part = content[i];
    if (part === undefined || part.type === "text" || part.type === "reasoning") {
      continue;
    }
    if (
      protocolPart(part).type === "data-work-lines" &&
      linesOf(part.data).some((line) => line.status === "running")
    ) {
      return true;
    }
  }
  return false;
}

function liveLineOf(m: LiveMessage | undefined): LiveLine {
  if (m == null || m.status?.type !== "running") return NO_LINE;
  const label = statusLabel(m.content);
  if (label !== THINKING_LABEL) return { ...NO_LINE, status: label };
  if (streamsLast(m.content, "reasoning")) return { ...NO_LINE, thought: true };
  if (streamsLast(m.content, "text") || aWorkLineRuns(m.content)) return NO_LINE;
  return { ...NO_LINE, status: label };
}

export function selectStatusLabel(m: LiveMessage | undefined): string | null {
  return liveLineOf(m).status;
}

export function selectThoughtLive(m: LiveMessage | undefined): boolean {
  return liveLineOf(m).thought;
}

export function selectLastChange(m: LiveMessage): string {
  const last = m.content.at(-1)?.status?.type ?? "";
  return `${String(m.content.length)}:${last}`;
}
