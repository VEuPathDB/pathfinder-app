"use client";

import { useChat } from "@ai-sdk/react";
import { AssistantRuntimeProvider, ThreadPrimitive } from "@assistant-ui/react";
import { useAISDKRuntime } from "@assistant-ui/react-ai-sdk";
import type { UIMessage } from "ai";

import {
  Conversation,
  ConversationContent,
  ConversationScrollButton,
} from "@/components/ai-elements/conversation";
import { THREAD_COLUMN } from "@/components/ai-elements/rhythm";
import { cn } from "@/lib/utils/cn";

import { AssistantMessage, UserMessage } from "../content/MessageRenderer";
import { RailToggle } from "../rail/RailToggle";
import type { RailSource } from "../rail/railSource";
import { RightRail } from "../rail/RightRail";
import { ReadOnlyThreadProvider } from "../readOnlyThread";
import { ChatHelpersProvider } from "../runtime/chatHelpersContext";

export function SharedThread({
  id,
  messages,
  rail,
}: {
  id: string;
  messages: UIMessage[];
  rail: RailSource | null;
}) {
  const chat = useChat({ id, messages });
  const runtime = useAISDKRuntime(chat);
  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ChatHelpersProvider value={chat}>
        <ReadOnlyThreadProvider value>
          <div className="relative flex h-full min-h-0 min-w-0">
            <div className="relative flex min-h-0 min-w-0 flex-1 flex-col">
              {rail !== null && <RailToggle source={rail} showHeader={false} />}
              <ThreadPrimitive.Root className="flex min-h-0 flex-1 flex-col">
                <Conversation>
                  <ConversationContent className={cn(THREAD_COLUMN, "pt-4")}>
                    <ThreadPrimitive.Messages
                      components={{ UserMessage, AssistantMessage }}
                    />
                  </ConversationContent>
                </Conversation>
                <ConversationScrollButton />
              </ThreadPrimitive.Root>
            </div>
            {rail !== null && <RightRail source={rail} />}
          </div>
        </ReadOnlyThreadProvider>
      </ChatHelpersProvider>
    </AssistantRuntimeProvider>
  );
}
