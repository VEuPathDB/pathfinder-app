import type { UIMessage } from "ai";
import { toolApprovalPayloadSchema } from "@strategist/shared/generated/zod/toolApprovalPayloadSchema";
import { toolSummaryPayloadSchema } from "@strategist/shared/generated/zod/toolSummaryPayloadSchema";

export function askedLine(
  messages: readonly UIMessage[],
  toolCallId: string,
  waiting: boolean,
): string | null {
  const lines = messages.flatMap((message) =>
    message.parts.flatMap((part) => {
      if (part.type !== "data-tool-summary") return [];
      const parsed = toolSummaryPayloadSchema.safeParse(part.data);
      return parsed.success && parsed.data.toolCallId === toolCallId
        ? [parsed.data.summary]
        : [];
    }),
  );
  return (waiting ? lines.at(-1) : lines[0]) ?? null;
}

export function recordedApproval(
  messages: readonly UIMessage[],
  toolCallId: string,
): { approvalId: string; approved: boolean } | null {
  for (const message of messages) {
    for (const part of message.parts) {
      if (part.type !== "data-tool-approval") continue;
      const parsed = toolApprovalPayloadSchema.safeParse(part.data);
      if (parsed.success && parsed.data.toolCallId === toolCallId) {
        return { approvalId: parsed.data.approvalId, approved: parsed.data.approved };
      }
    }
  }
  return null;
}
