"use client";

import { useAui } from "@assistant-ui/react";
import { Copy } from "lucide-react";

import { MessageAction } from "@/components/ai-elements/message";
import { shownTexts } from "@/lib/conversations/withdrawnText";

/** Copies the reply as the reader sees it, each withdrawn draft left out. */
export function CopyReplyAction() {
  const aui = useAui();
  return (
    <MessageAction
      tooltip="Copy response"
      onClick={() =>
        void navigator.clipboard.writeText(
          shownTexts(aui.message.getState().content).join("\n\n"),
        )
      }
    >
      <Copy />
    </MessageAction>
  );
}
