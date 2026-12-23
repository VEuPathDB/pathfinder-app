"use client";

import { MessageSquare, X } from "lucide-react";
import type { ReactElement, ReactNode } from "react";

import { ToolInput } from "@/components/ai-elements/tool";
import { Button } from "@/components/ui/button";
import { StatusCheckIcon } from "@/lib/components/StatusCheckIcon";

import { InlinePromptShell } from "./InlinePromptShell";

export type ApprovalDecision = "pending" | "approved" | "denied" | "answered";

export interface ApprovalCardProps {
  prompt: string;
  input: unknown;
  showRaw: boolean;
  onApprove: () => void;
  onDeny: () => void;
  decision: ApprovalDecision;
  /** What a decided card names, when the call names its target. */
  subject?: string | null;
  details?: ReactNode;
}

const DECIDED = {
  approved: { Icon: StatusCheckIcon, label: "Approved", className: "text-success" },
  denied: { Icon: X, label: "Denied", className: "text-destructive" },
  answered: {
    Icon: MessageSquare,
    label: "Answered in your next message",
    className: "text-muted-foreground",
  },
} as const;

function Decision({
  decision,
  subject,
}: {
  decision: keyof typeof DECIDED;
  subject: string | null;
}): ReactElement {
  const { Icon, label, className } = DECIDED[decision];
  return (
    <div
      data-testid="tool-approval-decision"
      className={`flex items-center gap-1.5 py-1 text-xs ${className}`}
    >
      <Icon className="size-3.5" aria-hidden />
      {label}
      {subject === null ? null : `: ${subject}`}
    </div>
  );
}

/** Inline prompt card shown where a pending approval action sits. */
export function ApprovalCard({
  prompt,
  input,
  showRaw,
  onApprove,
  onDeny,
  decision,
  subject = null,
  details = null,
}: ApprovalCardProps): ReactElement {
  if (decision !== "pending") {
    return <Decision decision={decision} subject={subject} />;
  }
  return (
    <InlinePromptShell badge="Needs your approval" testId="approval-card">
      <p
        data-testid="approval-card-title"
        className="text-[0.9375rem] leading-snug font-semibold text-foreground"
      >
        {prompt}
      </p>
      {details === null ? null : (
        <div data-testid="approval-card-details">{details}</div>
      )}
      {showRaw && <ToolInput input={input} className="p-0" />}
      <div data-testid="tool-approval-controls" className="flex justify-end gap-2 pt-1">
        <Button
          type="button"
          size="sm"
          variant="ghost"
          className="text-muted-foreground hover:text-foreground"
          onClick={onDeny}
          data-testid="tool-approval-deny"
        >
          Deny
        </Button>
        <Button
          type="button"
          size="sm"
          onClick={onApprove}
          data-testid="tool-approval-approve"
        >
          Approve
        </Button>
      </div>
    </InlinePromptShell>
  );
}
