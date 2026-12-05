import type { UIMessage } from "ai";
import { toolApprovalPayloadSchema } from "@strategist/shared/generated/zod/toolApprovalPayloadSchema";
import { toolSummaryPayloadSchema } from "@strategist/shared/generated/zod/toolSummaryPayloadSchema";

import { callLine } from "../../thread/callLine";

type CallRecord =
  | { kind: "line"; line: string }
  | { kind: "answer"; approvalId: string; approved: boolean };

function callRecords(messages: readonly UIMessage[], toolCallId: string): CallRecord[] {
  return messages.flatMap((message) =>
    message.parts.flatMap((part): CallRecord[] => {
      if (part.type === "data-tool-summary") {
        const line = toolSummaryPayloadSchema.safeParse(part.data);
        if (!line.success || line.data.toolCallId !== toolCallId) return [];
        const said = callLine(line.data.action, line.data.result);
        return said === null ? [] : [{ kind: "line", line: said }];
      }
      if (part.type === "data-tool-approval") {
        const answer = toolApprovalPayloadSchema.safeParse(part.data);
        return answer.success && answer.data.toolCallId === toolCallId
          ? [
              {
                kind: "answer",
                approvalId: answer.data.approvalId,
                approved: answer.data.approved,
              },
            ]
          : [];
      }
      return [];
    }),
  );
}

function lines(records: readonly CallRecord[]): string[] {
  return records.flatMap((record) => (record.kind === "line" ? [record.line] : []));
}

export function askedLine(
  messages: readonly UIMessage[],
  toolCallId: string,
  waiting: boolean,
): string | null {
  const records = callRecords(messages, toolCallId);
  const lastAnswer = records.map((record) => record.kind).lastIndexOf("answer");
  if (waiting) return lines(records).at(-1) ?? null;
  if (lastAnswer === -1) return lines(records)[0] ?? null;
  return lines(records.slice(0, lastAnswer)).at(-1) ?? null;
}

export function recordedApproval(
  messages: readonly UIMessage[],
  toolCallId: string,
): { approvalId: string; approved: boolean } | null {
  const answer = callRecords(messages, toolCallId)
    .flatMap((record) => (record.kind === "answer" ? [record] : []))
    .at(-1);
  return answer === undefined
    ? null
    : { approvalId: answer.approvalId, approved: answer.approved };
}
