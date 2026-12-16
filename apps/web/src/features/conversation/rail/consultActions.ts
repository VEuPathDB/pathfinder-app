"use client";

import type { UserQuestionAnswersPayload } from "@strategist/shared";
import type { UserQuestionAnswer } from "@strategist/shared/generated/types/UserQuestionAnswer";
import { getToolName, isToolUIPart, type UIMessage } from "ai";

import { recordProductEvent } from "@/lib/api/productEvents";
import { useConsultAnswersStore } from "@/state/useConsultAnswersStore";

interface ApprovalResponse {
  id: string;
  approved: boolean;
  reason?: string;
}

/** The chat's `id` is the conversation id the runtime opened it under. */
export interface ChatHelpersForApproval {
  id: string;
  addToolApprovalResponse: (response: ApprovalResponse) => void;
}

export const USER_QUESTION_ANSWERS_PART_TYPE = "data-user-question-answers" as const;

/** The consult carousel answers this tool's approval with the user's answers. */
export const CONSULT_TOOL_NAME = "consult_user";

/** The separation card answers this tool's approval with a yes or a no. */
export const ADOPTION_TOOL_NAME = "adopt_separating_strategy";

function answerCard(
  chat: ChatHelpersForApproval,
  toolName: string,
  response: ApprovalResponse,
): void {
  chat.addToolApprovalResponse(response);
  recordProductEvent({
    event: "card_answered",
    toolName,
    approved: response.approved,
    conversationId: chat.id,
  });
}

function submitAnswers(
  chat: ChatHelpersForApproval,
  toolName: string,
  approvalId: string,
  answers: UserQuestionAnswer[],
): void {
  useConsultAnswersStore.getState().recordAnswers(approvalId, answers);
  answerCard(chat, toolName, { id: approvalId, approved: true });
}

export function handleConsultSubmit(
  chat: ChatHelpersForApproval,
  pending: { approvalId: string },
  answers: UserQuestionAnswer[],
): void {
  submitAnswers(chat, CONSULT_TOOL_NAME, pending.approvalId, answers);
}

export const CONSULT_SKIP_REASON =
  "The researcher skipped these questions. Proceed using your recommended defaults and do not ask again.";

/** Skipping declines the consult with an explicit skip reason and no answers. */
export function handleConsultSkip(
  chat: ChatHelpersForApproval,
  pending: { approvalId: string },
): void {
  answerCard(chat, CONSULT_TOOL_NAME, {
    id: pending.approvalId,
    approved: false,
    reason: CONSULT_SKIP_REASON,
  });
}

/**
 * A yes builds the measured strategy and needs no words, so it is a plain
 * approval. A no carries the note as the denial's reason.
 */
export function handleAdoptionAnswer(
  chat: ChatHelpersForApproval,
  approvalId: string,
  answer: { accepted: boolean; note: string },
): void {
  const note = answer.note.trim();
  answerCard(chat, ADOPTION_TOOL_NAME, {
    id: approvalId,
    approved: answer.accepted,
    ...(answer.accepted || note === "" ? {} : { reason: note }),
  });
}

/** A consult carries answers on a yes; a declined one carries none. */
function carriesAnswers(toolName: string, approved: boolean): boolean {
  return approved && toolName === CONSULT_TOOL_NAME;
}

function answersPartsOf(part: UIMessage["parts"][number]): UIMessage["parts"] {
  if (!isToolUIPart(part) || part.state !== "approval-responded") return [part];
  if (!carriesAnswers(getToolName(part), part.approval.approved)) return [part];
  const data: UserQuestionAnswersPayload = {
    toolCallId: part.toolCallId,
    answers: useConsultAnswersStore.getState().answersFor(part.approval.id),
  };
  return [part, { type: USER_QUESTION_ANSWERS_PART_TYPE, data }];
}

/** Each answered consult carries its answers to the turn that resumes it. */
export function withConsultAnswers(messages: UIMessage[]): UIMessage[] {
  return messages.map((message) => ({
    ...message,
    parts: message.parts.flatMap(answersPartsOf),
  }));
}
