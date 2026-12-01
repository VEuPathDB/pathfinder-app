"use client";

import { useAuiState } from "@assistant-ui/react";
import { Copy } from "lucide-react";

import { MessageAction } from "@/components/ai-elements/message";
import { shownTexts } from "@/lib/conversations/withdrawnText";

/** Copies the reply as the reader sees it, each withdrawn draft left out. */
export function CopyReplyAction() {
  const content = useAuiState((s) => s.message.content);
  return (
    <MessageAction
      tooltip="Copy response"
      onClick={() =>
        void navigator.clipboard.writeText(shownTexts(content).join("\n\n"))
      }
    >
      <Copy />
    </MessageAction>
  );
}
