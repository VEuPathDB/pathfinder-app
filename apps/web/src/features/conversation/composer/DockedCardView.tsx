"use client";

import type { ReactElement } from "react";

import { SeparationCardView } from "../content/parts/SeparationCard";
import { ToolApprovalCard } from "../content/parts/ToolApprovalControls";
import type { OpenCard } from "../content/parts/cardAnswers";
import { ADOPTION_TOOL_NAME, CONSULT_TOOL_NAME } from "../rail/consultActions";
import type { DockedCard } from "./useDockedCard";

function CardBody({ card }: { card: OpenCard }): ReactElement | null {
  switch (card.toolName) {
    case ADOPTION_TOOL_NAME:
      return (
        <SeparationCardView messageId={card.messageId} toolCallId={card.toolCallId} />
      );
    default:
      return <ToolApprovalCard toolCallId={card.toolCallId} />;
  }
}

export function DockedCardView({
  docked,
}: {
  docked: DockedCard;
}): ReactElement | null {
  // Consult questions render inline in the message thread so they scroll with
  // the conversation instead of covering earlier text.
  if (docked.card === null || docked.card.toolName === CONSULT_TOOL_NAME) {
    return null;
  }
  return (
    <div
      data-testid="docked-card"
      className="max-h-[50vh] shrink-0 overflow-y-auto overscroll-contain"
    >
      <CardBody key={docked.card.approvalId} card={docked.card} />
    </div>
  );
}
