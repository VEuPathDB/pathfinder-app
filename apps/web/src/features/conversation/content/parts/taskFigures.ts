import type { UIMessage } from "ai";
import type { EdaPcaPart, EdaViz } from "@strategist/shared";
import { backgroundTaskStartedSchema } from "@strategist/shared/generated/zod/backgroundTaskStartedSchema";
import { edaPcaPartSchema } from "@strategist/shared/generated/zod/edaPcaPartSchema";
import { edaVizPartSchema } from "@strategist/shared/generated/zod/edaVizPartSchema";

import { isCurrentWire } from "../currentWire";

export type TaskFigurePart =
  { kind: "viz"; data: EdaViz } | { kind: "pca"; data: EdaPcaPart };

/** True when a `data-background-task-started` part in `messages` owns `taskId`. */
export function hasOwningTask(
  messages: readonly UIMessage[],
  taskId: string | null | undefined,
): boolean {
  if (taskId == null || taskId === "") return false;
  for (const message of messages) {
    for (const part of message.parts) {
      if (part.type !== "data-background-task-started" || !("data" in part)) {
        continue;
      }
      const parsed = backgroundTaskStartedSchema.safeParse(part.data);
      if (parsed.success && parsed.data.taskId === taskId) return true;
    }
  }
  return false;
}

/** Plots emitted by one durable task, in emission order. */
export function taskFigureParts(
  messages: readonly UIMessage[],
  taskId: string,
): TaskFigurePart[] {
  if (taskId === "") return [];
  const out: TaskFigurePart[] = [];
  for (const message of messages) {
    for (const part of message.parts) {
      if (!("data" in part)) continue;
      if (part.type === "data-eda.viz" && isCurrentWire(edaVizPartSchema, part.data)) {
        if (part.data.taskId === taskId) {
          out.push({ kind: "viz", data: part.data });
        }
      } else if (
        part.type === "data-eda.pca" &&
        isCurrentWire(edaPcaPartSchema, part.data)
      ) {
        if (part.data.taskId === taskId) {
          out.push({ kind: "pca", data: part.data });
        }
      }
    }
  }
  return out;
}
