"use client";

import { useChat } from "@ai-sdk/react";
import { toast } from "sonner";
import { useRef, useState } from "react";
import { useIsomorphicLayoutEffect } from "usehooks-ts";
import {
  type UIMessage,
  lastAssistantMessageIsCompleteWithApprovalResponses,
} from "ai";
import { useAISDKRuntime } from "@assistant-ui/react-ai-sdk";
import { useIsFetching, useQuery, useQueryClient } from "@tanstack/react-query";

import type { Strategy } from "@strategist/shared";
import { graphClearedSchema } from "@strategist/shared/generated/zod/graphClearedSchema";
import { graphSnapshotSchema } from "@strategist/shared/generated/zod/graphSnapshotSchema";
import { turnUsageSchema } from "@strategist/shared/generated/zod/turnUsageSchema";
import { turnWithdrawnPayloadSchema } from "@strategist/shared/generated/zod/turnWithdrawnPayloadSchema";

import { resumeDurableThread } from "@veupathdb/assistant-client/ai-sdk";

import { DEFAULT_ASSISTANT_ID } from "@/lib/assistants";
import { buildUrl, getAuthHeaders } from "@/lib/api/http";
import { useSettingsStore } from "@/state/useSettingsStore";
import { listStrategiesQueryOptions } from "@strategist/shared/generated/hooks/useListStrategies";
import { refetchStrategy, strategyQueryOptions } from "@/lib/api/strategy";
import { inferStepKind } from "@/features/strategy/graph/kind";
import { countStrategySteps } from "@/lib/strategy/stepCount";
import { getMyQuotaQueryKey } from "@strategist/shared/generated/hooks/useGetMyQuota";
import { listScratchpadNotesQueryOptions } from "@strategist/shared/generated/hooks/useListScratchpadNotes";
import { handleWdkAuthRefusal } from "@/state/useAuthGateStore";
import { railMayOpenItself, useLeftSidebarDrawn } from "@/state/useDockLayout";
import { useFirstMessageStore } from "@/state/useFirstMessageStore";
import { useRightRailStore } from "@/state/useRightRailStore";
import {
  focusedStepBadgesOf,
  useSelectedStepStore,
} from "@/state/useSelectedStepStore";
import { useSessionStore } from "@/state/useSessionStore";

import { conversationCursors } from "../api/assistantClient";
import { beginConversation } from "../api/beginConversation";

import { buildChatRequestBody } from "./buildRequestBody";
import type { ChatHelpers } from "./chatHelpersContext";
import { createDurableTransport } from "./durableTransport";
import { picksForTheTurn } from "./turnPicks";
import { ChatAttachmentAdapter } from "./chatAttachmentAdapter";
import { useReaderModel } from "./useReaderModel";
import { reduceWithdrawnTurns, withdrawPrompt } from "./withdrawnPrompt";

/** The turn a snapshot reports in flight, before any message of it is open. */
const SNAPSHOT_TURN = "snapshot-turn";

export const THREAD_STOPPED_FOLLOWING =
  "This conversation stopped following the work it has running; reload the page to read where that work got to.";

function reattachKey(conversationId: string): string[] {
  return ["conversations", conversationId, "reattach"];
}

function isStillMounted(ref: { readonly current: boolean }): boolean {
  return ref.current;
}

interface UseChatRuntimeArgs {
  conversationId: string;
  initialMessages?: UIMessage[];
  resume?: boolean;
  /** The snapshot ended at a prompt, so the thread has a turn to follow. */
  turnInFlight?: boolean;
  /** Re-reads the snapshot when a reattach tail advances nothing. */
  refetchSnapshot?: () => Promise<{ messages: UIMessage[]; cursor: number }>;
  /** The assistant this thread runs under. */
  assistantId?: string;
}

export function useChatRuntime({
  conversationId,
  initialMessages,
  resume = false,
  turnInFlight = false,
  refetchSnapshot,
  assistantId,
}: UseChatRuntimeArgs): {
  runtime: ReturnType<typeof useAISDKRuntime<UIMessage>>;
  chat: ChatHelpers;
} {
  const queryClient = useQueryClient();
  const leftDrawn = useLeftSidebarDrawn();
  const invalidateConversationList = () => {
    const siteId = useSessionStore.getState().selectedSite;
    void queryClient.invalidateQueries({
      queryKey: listStrategiesQueryOptions({ siteId }).queryKey,
    });
  };
  const [transport] = useState(() =>
    createDurableTransport({
      conversationId,
      eventsUrlFor: (id) => buildUrl(`/api/v1/conversations/${id}/events`),
      api: buildUrl("/api/v1/chat"),
      headers: () =>
        getAuthHeaders({
          accept: "text/event-stream",
          contentType: "application/json",
        }),
      prepareSendMessagesRequest: async ({ id, messages, trigger, body }) => {
        const siteId = useSessionStore.getState().selectedSite;
        const picks = picksForTheTurn(queryClient);
        const selected = useSelectedStepStore.getState();
        const selectedIds =
          selected.conversationId === conversationId ? selected.stepIds : [];
        const cachedStrategy = queryClient.getQueryData<Strategy | undefined>(
          strategyQueryOptions(conversationId).queryKey,
        );
        const focusSteps =
          selectedIds.length > 0
            ? focusedStepBadgesOf(cachedStrategy?.steps ?? [], selectedIds)
            : [];
        const focusStepId = focusSteps[0]?.stepId ?? selectedIds[0];
        useFirstMessageStore.getState().rememberFirstMessage(conversationId, messages);
        const begun = await beginConversation(conversationId, {
          siteId,
          ...(assistantId !== undefined && { assistantId }),
        });
        if (begun.isNew) invalidateConversationList();
        const lastMessage = messages.at(-1);
        if (focusSteps.length > 0 && lastMessage?.role === "user") {
          useSelectedStepStore.getState().recordSubmitted(lastMessage.id, focusSteps);
        }
        if (focusStepId !== undefined) {
          useSelectedStepStore.getState().clearStep();
        }
        return {
          body: buildChatRequestBody({
            conversationId,
            siteId,
            id,
            trigger,
            messages,
            baseBody: body as Record<string, unknown> | undefined,
            ...(focusStepId !== undefined && { focusStepId }),
            ...(focusSteps.length > 0 && { focusSteps }),
            phaseModels: picks.models,
            phaseReasoning: picks.reasoning,
            codeExecutionEnabled: picks.codeExecutionEnabled,
            // A thread keeps the assistant it was created with, so only the
            // message that created it names one.
            ...(begun.isNew && assistantId !== undefined && { assistantId }),
          }),
        };
      },
    }),
  );

  const chatApi = useChat<UIMessage>({
    id: conversationId,
    throttle: 50,
    generateId: () => crypto.randomUUID(),
    ...(initialMessages !== undefined && { messages: initialMessages }),
    transport,
    sendAutomaticallyWhen: lastAssistantMessageIsCompleteWithApprovalResponses,
    onData: (dataPart) => {
      switch (dataPart.type) {
        case "data-conversation-title":
          invalidateConversationList();
          break;
        case "data-scratchpad-updated":
          void queryClient.invalidateQueries({
            queryKey: listScratchpadNotesQueryOptions(conversationId).queryKey,
          });
          break;
        case "data-graph-snapshot": {
          const parsed = graphSnapshotSchema.safeParse(dataPart.data);
          if (!parsed.success) {
            console.warn("Ignoring malformed data-graph-snapshot", parsed.error);
            break;
          }
          void refetchStrategy(queryClient, conversationId);
          if (parsed.data.nodes.length > 0 && railMayOpenItself(leftDrawn)) {
            useRightRailStore.getState().openPanelId(conversationId, "strategy", {
              strategyStepCount: countStrategySteps(
                parsed.data.nodes.map((node) => ({ kind: inferStepKind(node) })),
              ),
            });
          }
          break;
        }
        case "data-graph-cleared": {
          const parsed = graphClearedSchema.safeParse(dataPart.data);
          if (!parsed.success) {
            console.warn("Ignoring malformed data-graph-cleared", parsed.error);
            break;
          }
          void refetchStrategy(queryClient, conversationId);
          break;
        }
        case "data-turn-withdrawn": {
          const parsed = turnWithdrawnPayloadSchema.safeParse(dataPart.data);
          if (!parsed.success) {
            console.warn("Ignoring malformed data-turn-withdrawn", parsed.error);
            break;
          }
          const { messageId } = parsed.data;
          if (messageId === undefined || messageId === null) break;
          const withdrawn = withdrawPrompt(chatApi.messages, messageId);
          chatApi.setMessages(
            (messages) => withdrawPrompt(messages, messageId).messages,
          );
          if (withdrawn.text !== null) {
            runtime.thread.composer.setText(withdrawn.text);
            useFirstMessageStore
              .getState()
              .forgetWithdrawnMessage(conversationId, withdrawn.text);
          }
          break;
        }
        case "data-turn-usage": {
          const parsed = turnUsageSchema.safeParse(dataPart.data);
          if (!parsed.success) {
            console.warn("Ignoring malformed data-turn-usage", parsed.error);
            break;
          }
          const usage = parsed.data;
          const detailKey = strategyQueryOptions(conversationId).queryKey;
          queryClient.setQueryData<Strategy | null>(detailKey, (prev) =>
            prev == null
              ? prev
              : {
                  ...prev,
                  totalTokens: usage.totalTokens,
                  totalCostUsd: usage.costUsd,
                },
          );
          void queryClient.invalidateQueries({ queryKey: getMyQuotaQueryKey() });
          break;
        }
      }
    },
    onError: (err) => {
      if (handleWdkAuthRefusal(err)) return;
      // The thread's own turn draws its error; a refused follow draws nothing,
      // so the user is told that the work it was reading runs on unread.
      if (queryClient.isFetching({ queryKey: reattachKey(conversationId) }) > 0) {
        toast.error(THREAD_STOPPED_FOLLOWING);
      }
    },
    onFinish: () => {
      setDelivered(conversationCursors.read(conversationId));
      chatApi.setMessages(reduceWithdrawnTurns);
      void refetchStrategy(queryClient, conversationId);
      invalidateConversationList();
      void queryClient.invalidateQueries({ queryKey: getMyQuotaQueryKey() });
    },
  });

  // The thread has one turn to follow at a time: the one the snapshot found
  // running when this view opened, and then every message a park leaves open.
  const [snapshotTurn, setSnapshotTurn] = useState(() => resume && turnInFlight);
  const openMessageId = conversationCursors.readOpenMessage(conversationId)?.messageId;
  const turnToFollow = openMessageId ?? (snapshotTurn ? SNAPSHOT_TURN : null);
  // Every turn boundary the log delivers grants one follow. The cursor stands
  // still while a tail reports no turn in flight, so a silent thread is read
  // once and not polled. It is state, so the key advances with it.
  const [delivered, setDelivered] = useState(() =>
    conversationCursors.read(conversationId),
  );
  const following = useIsFetching({ queryKey: reattachKey(conversationId) }) > 0;

  const mounted = useRef(true);
  useIsomorphicLayoutEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  // A tail on an idle thread ends a turn started meanwhile, so a thread reads
  // only while it holds no stream of its own.
  const reattachQuery = useQuery({
    queryKey: [...reattachKey(conversationId), turnToFollow, delivered],
    queryFn: async () => {
      const before = conversationCursors.read(conversationId);
      await resumeDurableThread(chatApi, transport);
      if (!isStillMounted(mounted)) return turnToFollow;
      let after = conversationCursors.read(conversationId);
      if (after === before && refetchSnapshot !== undefined) {
        const fresh = await refetchSnapshot();
        if (!isStillMounted(mounted)) return turnToFollow;
        if (fresh.cursor > before) {
          chatApi.setMessages(fresh.messages);
          after = fresh.cursor;
        }
      }
      setDelivered(after);
      setSnapshotTurn(false);
      return turnToFollow;
    },
    enabled: turnToFollow !== null && !following && chatApi.status === "ready",
    staleTime: Infinity,
    gcTime: 0,
    retry: false,
  });

  const { reader } = useReaderModel(assistantId ?? DEFAULT_ASSISTANT_ID);
  const codeExecutionEnabled = useSettingsStore((s) => s.codeExecutionEnabled);
  const reading = (following || reattachQuery.isFetching) && chatApi.status === "ready";
  const runtime = useAISDKRuntime(
    reading ? { ...chatApi, status: "submitted" } : chatApi,
    {
      adapters: {
        attachments: new ChatAttachmentAdapter(reader, { codeExecutionEnabled }),
      },
    },
  );

  return { runtime, chat: chatApi };
}
