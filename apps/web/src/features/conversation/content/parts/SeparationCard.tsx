"use client";

import { useAuiState } from "@assistant-ui/react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

import { handleAdoptionAnswer } from "../../rail/consultActions";
import { useChatHelpers } from "../../runtime/chatHelpersContext";
import { InlinePromptShell } from "../../thread/InlinePromptShell";
import { isOpenCard } from "./cardAnswers";
import { findAdoption } from "./separationCardData";

const DECISION_TEXT = {
  accepted: "You said yes.",
  declined: "You said no.",
  answered: "You answered in your next message.",
  unasked: "Built at once: no strategy was replaced, so nothing was asked.",
} as const;

/** The card that offers a separation run's strategy. Its question is the
 * run's own, written from the counts the site returned. */
export function SeparationCard({ toolCallId }: { toolCallId: string }) {
  const currentId = useAuiState((s) => s.message.id);
  const isRunning = useAuiState((s) => s.thread.isRunning);
  const chat = useChatHelpers();
  if (isRunning && isOpenCard(chat.messages, toolCallId)) return null;
  return <SeparationCardView messageId={currentId} toolCallId={toolCallId} />;
}

export function SeparationCardView({
  messageId,
  toolCallId,
}: {
  messageId: string;
  toolCallId: string;
}) {
  const chat = useChatHelpers();
  const [note, setNote] = useState("");
  const card = findAdoption(chat.messages, messageId, toolCallId);
  if (card === null) return null;
  if (card.decision !== "pending") {
    return (
      <div
        data-testid="separation-card"
        className="space-y-2 rounded-xl border border-border/80 bg-muted/25 px-4 py-3"
      >
        <p data-testid="separation-question" className="text-sm text-foreground">
          {card.question}
        </p>
        <p data-testid="separation-decision" className="text-xs text-muted-foreground">
          {DECISION_TEXT[card.decision]}
        </p>
      </div>
    );
  }
  return (
    <InlinePromptShell badge="Needs your approval" testId="separation-card">
      <p
        data-testid="separation-question"
        className="text-[0.9375rem] leading-snug font-semibold text-foreground"
      >
        {card.question}
      </p>
      <Textarea
        value={note}
        onChange={(e) => setNote(e.target.value)}
        placeholder="Why not? (optional, sent with a no)"
        rows={2}
        aria-label="Why not"
        className="min-h-9 resize-none border-border/70 bg-transparent text-sm placeholder:text-muted-foreground"
      />
      <div className="flex items-center justify-end gap-2 pt-1">
        <Button
          type="button"
          size="sm"
          variant="ghost"
          className="text-muted-foreground hover:text-foreground"
          onClick={() =>
            handleAdoptionAnswer(chat, card.approvalId, { accepted: false, note })
          }
        >
          No
        </Button>
        <Button
          type="button"
          size="sm"
          onClick={() =>
            handleAdoptionAnswer(chat, card.approvalId, { accepted: true, note })
          }
        >
          Yes
        </Button>
      </div>
    </InlinePromptShell>
  );
}
