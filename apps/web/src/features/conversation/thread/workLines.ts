import { taskLifecycle, type MessageLike } from "@veupathdb/assistant-client";
import type { CallStatus, WorkLine } from "@strategist/shared";
import { backgroundTaskStartedSchema } from "@strategist/shared/generated/zod/backgroundTaskStartedSchema";
import { workLinesSchema } from "@strategist/shared/generated/zod/workLinesSchema";

export type ShownStatus = CallStatus | "stopped";

export interface TurnEnd {
  ended: boolean;
  answeredLater: boolean;
  tasksRunning: ReadonlySet<string>;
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

export function linesOf(data: unknown): WorkLine[] {
  return workLinesSchema.safeParse(data).data?.lines ?? [];
}
