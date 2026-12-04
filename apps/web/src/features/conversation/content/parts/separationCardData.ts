import type { SeparationOffer } from "@strategist/shared";
import { separationReportSchema } from "@strategist/shared/generated/zod/separationReportSchema";
import { getToolName, isToolUIPart, type UIMessage } from "ai";
import { z } from "zod";

import { ADOPTION_TOOL_NAME } from "../../rail/consultActions";
import { askedLine, recordedApproval } from "./callRecords";
import { answeredInALaterMessage } from "./cardAnswers";
import { answeredDecision } from "./consultData";

export type SeparationCardData = { offer: SeparationOffer; question: string } & (
  | { decision: "pending"; approvalId: string }
  | { decision: "accepted" | "declined" | "answered" | "unasked" }
);

const adoptionInputSchema = z.object({ task_id: z.string() });
const separationPartSchema = z.object({
  type: z.literal("data-separation-result"),
  data: separationReportSchema,
});

/** The offer a separation run reported under this task, in any message. */
function offerOf(messages: UIMessage[], taskId: string): SeparationOffer | null {
  for (const message of messages) {
    for (const part of message.parts) {
      const parsed = separationPartSchema.safeParse(part);
      if (parsed.success && parsed.data.data.taskId === taskId) {
        return parsed.data.data.offer ?? null;
      }
    }
  }
  return null;
}

/** The separation card this adoption call carries, once its approval is asked. */
export function findAdoption(
  messages: UIMessage[],
  messageId: string,
  toolCallId: string,
): SeparationCardData | null {
  const message = messages.find((m) => m.id === messageId);
  for (const part of message?.parts ?? []) {
    if (!isToolUIPart(part) || part.toolCallId !== toolCallId) continue;
    if (getToolName(part) !== ADOPTION_TOOL_NAME) return null;
    const input = adoptionInputSchema.safeParse(part.input);
    const offer = input.success ? offerOf(messages, input.data.task_id) : null;
    if (offer === null) return null;
    const waiting = part.state === "approval-requested";
    const question = askedLine(messages, toolCallId, waiting) ?? offer.question;
    if (part.state === "approval-requested") {
      return answeredInALaterMessage(messages, messageId)
        ? { offer, question, decision: "answered" }
        : { offer, question, decision: "pending", approvalId: part.approval.id };
    }
    const approved =
      part.approval?.approved ?? recordedApproval(messages, toolCallId)?.approved;
    const decision = answeredDecision(part.state, approved);
    if (decision === null) return null;
    return approved === undefined
      ? { offer, question: offer.question, decision: "unasked" }
      : { offer, question, decision };
  }
  return null;
}
