"use client";

import { useId, useState, type ReactElement } from "react";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { allowInThisConversation, setAlwaysAllowed } from "@/lib/api/accountReads";

import { InlinePromptShell } from "../../thread/InlinePromptShell";

export const ACCOUNT_READ_TOOL = "ask_to_read_the_account";

const askedInput = z.object({ what: z.string() });

export function accountReadWhat(input: unknown): string {
  return askedInput.safeParse(input).data?.what ?? "";
}

function AllowanceBox({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}): ReactElement {
  const id = useId();
  return (
    <div className="flex items-center gap-2 text-sm text-foreground">
      <Checkbox
        id={id}
        checked={checked}
        onCheckedChange={(next) => onChange(next === true)}
      />
      <label htmlFor={id}>{label}</label>
    </div>
  );
}

export function AccountReadCard({
  conversationId,
  what,
  onAnswer,
}: {
  conversationId: string;
  what: string;
  onAnswer: (allowed: boolean) => void;
}): ReactElement {
  const [thisConversation, setThisConversation] = useState(false);
  const [everyConversation, setEveryConversation] = useState(false);
  const [sending, setSending] = useState(false);

  const allow = async () => {
    setSending(true);
    if (thisConversation) await allowInThisConversation(conversationId);
    if (everyConversation) await setAlwaysAllowed(true);
    onAnswer(true);
  };

  return (
    <InlinePromptShell badge="Needs your approval" testId="account-read-card">
      <p className="text-[0.9375rem] leading-snug font-semibold text-foreground">
        Let Strategist read your strategies, other conversations or gene sets?
      </p>
      <p
        data-testid="account-read-what"
        className="text-sm leading-relaxed text-muted-foreground"
      >
        {what}
      </p>
      <div className="space-y-1.5">
        <AllowanceBox
          label="Always allow in this conversation"
          checked={thisConversation}
          onChange={setThisConversation}
        />
        <AllowanceBox
          label="Always allow in all conversations"
          checked={everyConversation}
          onChange={setEveryConversation}
        />
      </div>
      <div className="flex justify-end gap-2 pt-1">
        <Button
          size="sm"
          variant="ghost"
          className="text-muted-foreground hover:text-foreground"
          disabled={sending}
          onClick={() => onAnswer(false)}
        >
          Don&apos;t allow
        </Button>
        <Button size="sm" disabled={sending} onClick={() => void allow()}>
          Allow
        </Button>
      </div>
    </InlinePromptShell>
  );
}
