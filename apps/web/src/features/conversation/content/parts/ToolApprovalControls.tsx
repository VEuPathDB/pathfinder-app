"use client";

import {
  getToolName,
  isToolUIPart,
  type DynamicToolUIPart,
  type ToolUIPart,
  type UIMessage,
} from "ai";
import type { ReactElement } from "react";
import { toast } from "sonner";
import type { AuditStartCard } from "@strategist/shared/generated/types/AuditStartCard";
import { auditStartCardSchema } from "@strategist/shared/generated/zod/auditStartCardSchema";

import { recordProductEvent } from "@/lib/api/productEvents";
import {
  ApprovalCard,
  type ApprovalDecision,
} from "@/features/conversation/thread/ApprovalCard";
import {
  approvalPromptFor,
  approvalSubjectFor,
} from "@/features/conversation/toolNames";

import { ADOPTION_TOOL_NAME, CONSULT_TOOL_NAME } from "../../rail/consultActions";
import { useChatHelpers } from "../../runtime/chatHelpersContext";
import { useThreadDevMode } from "../../thread/useThreadDevMode";
import { askedLine, recordedApproval } from "./callRecords";
import { answeredInALaterMessage, isOpenCard } from "./cardAnswers";
import { ACCOUNT_READ_TOOL, AccountReadCard, accountReadWhat } from "./AccountReadCard";
import { AuditStartDetails } from "./AuditStartDetails";

/** The tools whose approval their own card answers. */
const CARD_TOOLS: ReadonlySet<string> = new Set([
  CONSULT_TOOL_NAME,
  ADOPTION_TOOL_NAME,
]);

export interface ToolApprovalView {
  approvalId: string;
  toolName: string;
  input: ToolUIPart["input"];
  decision: ApprovalDecision;
  /** The first line the thread holds for this call: the one written when it asked. */
  asked: string | null;
  auditStart: AuditStartCard | null;
}

function decisionOf(part: ToolUIPart | DynamicToolUIPart): ApprovalDecision {
  switch (part.state) {
    case "approval-requested":
      return "pending";
    case "approval-responded":
      return part.approval.approved ? "approved" : "denied";
    case "output-denied":
      return "denied";
    case "input-streaming":
    case "input-available":
    case "output-available":
    case "output-error":
      return "approved";
  }
}

export function auditStartCardOf(
  messages: UIMessage[],
  toolCallId: string,
): AuditStartCard | null {
  for (const message of messages) {
    for (const part of message.parts) {
      if (part.type !== "data-audit-start") continue;
      const parsed = auditStartCardSchema.safeParse(part.data);
      if (parsed.success && parsed.data.toolCallId === toolCallId) {
        return parsed.data;
      }
    }
  }
  return null;
}

function recordedAnswer(
  messages: UIMessage[],
  toolCallId: string,
): { approvalId: string; decision: ApprovalDecision } | null {
  const recorded = recordedApproval(messages, toolCallId);
  return recorded === null
    ? null
    : {
        approvalId: recorded.approvalId,
        decision: recorded.approved ? "approved" : "denied",
      };
}

/** The approval carried by one tool call, across every message in the thread. */
export function findToolApproval(
  messages: UIMessage[],
  toolCallId: string,
): ToolApprovalView | null {
  for (const message of messages) {
    for (const part of message.parts) {
      if (!isToolUIPart(part) || part.toolCallId !== toolCallId) continue;
      const recorded = recordedAnswer(messages, toolCallId);
      const answer =
        part.approval === undefined
          ? recorded
          : {
              approvalId: part.approval.id,
              decision:
                part.state === "approval-requested"
                  ? answeredInALaterMessage(messages, message.id)
                    ? "answered"
                    : (recorded?.decision ?? decisionOf(part))
                  : decisionOf(part),
            };
      if (answer === null) continue;
      return {
        ...answer,
        toolName: getToolName(part),
        input: part.input,
        asked: askedLine(
          messages,
          toolCallId,
          part.state === "approval-requested" && recorded === null,
        ),
        auditStart: auditStartCardOf(messages, toolCallId),
      };
    }
  }
  return null;
}

function shownApproval(
  messages: UIMessage[],
  toolCallId: string,
): ToolApprovalView | null {
  const approval = findToolApproval(messages, toolCallId);
  return approval === null || CARD_TOOLS.has(approval.toolName) ? null : approval;
}

export function toolPartDrawsNothing(
  messages: UIMessage[],
  toolName: string,
  toolCallId: string,
): boolean {
  return !CARD_TOOLS.has(toolName) && shownApproval(messages, toolCallId) === null;
}

export function ToolApprovalControls({
  toolCallId,
}: {
  toolCallId: string;
}): ReactElement | null {
  const chat = useChatHelpers();
  const isRunning = chat.status === "submitted" || chat.status === "streaming";
  if (isRunning && isOpenCard(chat.messages, toolCallId)) return null;
  return <ToolApprovalCard toolCallId={toolCallId} />;
}

export function ToolApprovalCard({
  toolCallId,
}: {
  toolCallId: string;
}): ReactElement | null {
  const chat = useChatHelpers();
  const { showRaw } = useThreadDevMode();
  const approval = shownApproval(chat.messages, toolCallId);
  if (approval === null) return null;

  const respond = (approved: boolean) => {
    Promise.resolve(
      chat.addToolApprovalResponse({ id: approval.approvalId, approved }),
    ).catch(() => {
      toast.error("Approval could not be sent");
    });
    recordProductEvent({
      event: "card_answered",
      toolName: approval.toolName,
      approved,
      conversationId: chat.id,
    });
  };

  if (approval.toolName === ACCOUNT_READ_TOOL && approval.decision === "pending") {
    return (
      <AccountReadCard
        conversationId={chat.id}
        what={accountReadWhat(approval.input)}
        onAnswer={respond}
      />
    );
  }

  return (
    <ApprovalCard
      prompt={approvalPromptFor(approval.toolName, approval.asked)}
      input={approval.input}
      showRaw={showRaw}
      onApprove={() => respond(true)}
      onDeny={() => respond(false)}
      decision={approval.decision}
      subject={approvalSubjectFor(approval.toolName, approval.asked)}
      details={
        approval.auditStart === null ? null : (
          <AuditStartDetails card={approval.auditStart} />
        )
      }
    />
  );
}
