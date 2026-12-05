import { taskLifecycle, type MessageLike } from "@veupathdb/assistant-client";
import type { CallStatus, WorkLine } from "@strategist/shared";
import { backgroundTaskStartedSchema } from "@strategist/shared/generated/zod/backgroundTaskStartedSchema";
import { workLinesSchema } from "@strategist/shared/generated/zod/workLinesSchema";

import { protocolPart, type StructuralPart } from "../parts";

export const WORK_LINES_KIND = "data-work-lines";

export type ShownStatus = CallStatus | "stopped";

export interface TurnEnd {
  ended: boolean;
  answeredLater: boolean;
  tasksRunning: ReadonlySet<string>;
}

function shares(line: WorkLine, ids: ReadonlySet<string>): boolean {
  return line.callIds.some((id) => ids.has(id));
}

function settled(earlier: WorkLine, later: WorkLine): WorkLine {
  const lookups = later.lookups ?? "";
  return {
    ...later,
    lookups: lookups === "" ? (earlier.lookups ?? "") : lookups,
    callIds: [...new Set([...earlier.callIds, ...later.callIds])],
  };
}

function merged(held: readonly WorkLine[], line: WorkLine): WorkLine[] {
  const ids = new Set(line.callIds);
  const at = held.findIndex((each) => shares(each, ids));
  const earlier = held[at];
  if (earlier === undefined) return [...held, line];
  const kept = held.filter((each, index) => index === at || !shares(each, ids));
  return kept.map((each) => (each === earlier ? settled(earlier, line) : each));
}

export function linesOf(content: readonly StructuralPart[]): WorkLine[] {
  return content
    .map(protocolPart)
    .filter((part) => part.type === WORK_LINES_KIND)
    .flatMap((part) => workLinesSchema.safeParse(part.data).data?.lines ?? [])
    .reduce<WorkLine[]>(merged, []);
}

export function lineText(line: WorkLine): string {
  const reason = line.reason ?? "";
  return reason === "" ? line.action : `${line.action}, ${reason}`;
}

export function summaryOf(lines: readonly WorkLine[]): string {
  const [first, ...rest] = lines;
  if (first === undefined) return "";
  if (rest.length === 0) return lineText(first);
  const steps = rest.length === 1 ? "step" : "steps";
  return `${lineText(first)} and ${String(rest.length)} more ${steps}`;
}

export function toolsWithTasksRunning(
  messages: readonly MessageLike[],
  message: MessageLike,
): Set<string> {
  const started = message.parts
    .filter((part) => part.type === "data-background-task-started")
    .flatMap((part) => backgroundTaskStartedSchema.safeParse(part.data).data ?? []);
  const open = started.filter(
    (task) => taskLifecycle(messages, task.taskId).completed === null,
  );
  return new Set(open.map((task) => task.toolName));
}

export function shownStatus(
  status: CallStatus,
  end: TurnEnd,
  tools: readonly string[],
): ShownStatus {
  const runsOn = tools.some((tool) => end.tasksRunning.has(tool));
  if (status === "running" && end.ended && !runsOn) return "stopped";
  if (status === "waiting" && end.answeredLater) return "stopped";
  return status;
}
