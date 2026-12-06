"use client";

import { ThreadPrimitive, useAui, useAuiEvent } from "@assistant-ui/react";
import { useState } from "react";

import {
  Conversation,
  ConversationContent,
  ConversationScrollButton,
} from "@/components/ai-elements/conversation";
import { THREAD_COLUMN } from "@/components/ai-elements/rhythm";
import { withBasePath } from "@/lib/basePath";
import { chatUrl } from "@/lib/routes";
import { cn } from "@/lib/utils/cn";
import { useSessionStore } from "@/state/useSessionStore";

import { ChatEmptyState } from "./ChatEmptyState";
import { Composer } from "./composer/Composer";
import {
  AssistantMessage,
  UserEditComposer,
  UserMessage,
} from "./content/MessageRenderer";

function ChatUrlSync({ conversationId }: { conversationId: string }) {
  useAuiEvent("thread.runStart", () => {
    if (typeof window === "undefined") return;
    const target = withBasePath(chatUrl(conversationId));
    if (!window.location.pathname.startsWith(target)) {
      window.history.replaceState(null, "", target);
    }
  });
  return null;
}

export function ChatThread({
  conversationId,
  assistantId,
}: {
  conversationId: string;
  assistantId: string;
}) {
  const aui = useAui();
  const pendingSubmission = useSessionStore((s) => s.pendingUserSubmission);
  const [fired, setFired] = useState<typeof pendingSubmission>(null);
  if (
    pendingSubmission !== null &&
    pendingSubmission.conversationId === conversationId &&
    fired !== pendingSubmission
  ) {
    const content = pendingSubmission.content;
    setFired(pendingSubmission);
    queueMicrotask(() => {
      useSessionStore.getState().setPendingUserSubmission(null);
      aui.thread.append(content);
    });
  }
  return (
    <>
      <ChatUrlSync conversationId={conversationId} />
      <ThreadPrimitive.Root className="flex h-full min-h-0 flex-col">
        <ThreadBody assistantId={assistantId} />
        <Composer conversationId={conversationId} assistantId={assistantId} />
      </ThreadPrimitive.Root>
    </>
  );
}

function ThreadBody({ assistantId }: { assistantId: string }) {
  return (
    <>
      <Conversation>
        <ConversationContent
          data-testid="thread-messages"
          className={cn(THREAD_COLUMN, "pt-14 max-sm:pt-4")}
        >
          <ChatEmptyState assistantId={assistantId} />
          <ThreadPrimitive.Messages
            components={{
              UserMessage,
              UserEditComposer,
              AssistantMessage,
            }}
          />
        </ConversationContent>
      </Conversation>
      <ConversationScrollButton />
    </>
  );
}
