"use client";

import { useAui, useAuiState, type ThreadMessage } from "@assistant-ui/react";
import { z } from "zod";

import { isInputRejected, toUserMessage } from "@/lib/api/errors";

import { FailureNotice } from "./FailureNotice";
import { StoppedNotice } from "./StoppedNotice";

const ASSISTANT_ERROR_DEFAULT = "The model couldn't finish this turn.";

type FailureCarrier = {
  status?: { type: string; reason?: string; error?: unknown };
  content: readonly { type: string; name?: string }[];
};

const FAILURE_PART_NAMES: ReadonlySet<string> = new Set([
  "turn-failed",
  "turn-withdrawn",
]);

function isFailedPart(part: { type: string; name?: string }): boolean {
  const name = part.type === "data" ? part.name : part.type.replace(/^data-/, "");
  return name !== undefined && FAILURE_PART_NAMES.has(name);
}

const rawErrorSchema = z.union([
  z.string().min(1),
  z.object({ message: z.string().min(1) }).transform((value) => value.message),
]);

export function selectAssistantErrorDetail(m: FailureCarrier): string | null {
  if (m.status?.type !== "incomplete") return null;
  if (m.status.reason === "cancelled") return null;
  if (m.content.some(isFailedPart)) return null;
  const raw = rawErrorSchema.safeParse(m.status.error);
  if (!raw.success) return ASSISTANT_ERROR_DEFAULT;
  return toUserMessage(new Error(raw.data), ASSISTANT_ERROR_DEFAULT);
}

export function selectInputRejected(m: Pick<FailureCarrier, "status">): boolean {
  if (m.status?.type !== "incomplete") return false;
  const raw = rawErrorSchema.safeParse(m.status.error);
  return raw.success && isInputRejected(new Error(raw.data));
}

export function AssistantErrorCard() {
  const aui = useAui();
  const detail = useAuiState((s) => selectAssistantErrorDetail(s.message));
  const rejected = useAuiState((s) => selectInputRejected(s.message));
  const index = useAuiState((s) => s.message.index);
  if (typeof detail !== "string") return null;
  if (!rejected) return <FailureNotice detail={detail} />;
  return (
    <FailureNotice
      detail={detail}
      retry={false}
      onEdit={() =>
        aui.thread
          .message({ index: index - 1 })
          .composer()
          .beginEdit()
      }
    />
  );
}

function selectAssistantStopped(m: ThreadMessage): boolean {
  return m.status?.type === "incomplete" && m.status.reason === "cancelled";
}

export function AssistantStoppedNotice() {
  const stopped = useAuiState((s) => selectAssistantStopped(s.message));
  if (stopped !== true) return null;
  return <StoppedNotice />;
}
