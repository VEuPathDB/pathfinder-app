"use client";

import { AssistantRuntimeProvider } from "@assistant-ui/react";
import { useQuery } from "@tanstack/react-query";
import type { UIMessage } from "ai";
import dynamic from "next/dynamic";
import { redirect } from "next/navigation";
import { useState } from "react";
import { ErrorBoundary } from "react-error-boundary";

import type { Strategy } from "@strategist/shared";
import { resolveAssistantId } from "@/lib/assistants";
import { assistantClient } from "@/features/conversation/api/assistantClient";
import { conversationSnapshotOptions } from "@/features/conversation/api/conversationSnapshot";
import { chatRoot } from "@/lib/routes";
import { useSessionStore } from "@/state/useSessionStore";
import { Spinner } from "@/components/ui/spinner";
import {
  useConversationDetail,
  useConversationExists,
} from "@/state/useConversationExists";
import { useRightRailStore } from "@/state/useRightRailStore";
import { useSelectedStepStore } from "@/state/useSelectedStepStore";
import { cn } from "@/lib/utils/cn";

import { ChatThread } from "./ChatThread";
import { ChatViewError } from "./ChatViewError";
import { SiteDatasetUrlProvider } from "@/features/strategy/graph/components/OpenStudyLink";
import { StrategyBottomDrawer } from "./components/StrategyBottomDrawer";
import { WorkspaceTabs, type WorkspaceTab } from "./components/WorkspaceTabs";
import { RailToggle } from "./rail/RailToggle";
import { RightRail } from "./rail/RightRail";
import { useOwnerRailSource } from "./rail/useOwnerRailSource";
import { useStrategyStepSelection } from "./rail/useStrategyStepSelection";
import { ChatHelpersProvider } from "./runtime/chatHelpersContext";
import { useChatRuntime } from "./runtime/useChatRuntime";

function TabLoading() {
  return (
    <div className="flex flex-1 items-center justify-center bg-card">
      <Spinner className="size-5" />
    </div>
  );
}

const GeneResultsTab = dynamic(
  () => import("./results/GeneResultsTab").then((module) => module.GeneResultsTab),
  { loading: TabLoading },
);
const GenomeViewTab = dynamic(
  () => import("./results/GenomeViewTab").then((module) => module.GenomeViewTab),
  { loading: TabLoading },
);

export function ChatView({
  conversationId,
  resumable = false,
  requestedAssistantId = null,
}: {
  conversationId: string;
  resumable?: boolean;
  /** The assistant the URL names, honoured only by a thread that is new. */
  requestedAssistantId?: string | null;
}) {
  const selectedSite = useSessionStore((s) => s.selectedSite);
  const conversationsHref = chatRoot();

  const exists = useConversationExists(conversationId);
  // A thread with no row when this view opened renders from local state; it
  // waits for no read, and it is never sent back to the conversation list.
  const [mountedAsDraft] = useState(() => !exists);
  const detailQuery = useConversationDetail(conversationId);
  const messagesQuery = useQuery({
    ...conversationSnapshotOptions(conversationId),
    enabled: !mountedAsDraft,
  });

  if (!mountedAsDraft && detailQuery.isFetched && detailQuery.data === null) {
    redirect(conversationsHref);
  }

  if (!mountedAsDraft && (detailQuery.isPending || messagesQuery.isPending)) {
    return (
      <div className="flex h-full items-center justify-center bg-card">
        <Spinner className="size-5" />
      </div>
    );
  }

  const strategy = detailQuery.data ?? null;
  const siteId = strategy?.siteId ?? selectedSite;
  const assistantId = resolveAssistantId({
    existing: strategy?.assistantId,
    requested: requestedAssistantId,
  });

  return (
    // A thread that cannot render leaves the rest of the app reachable.
    <ErrorBoundary
      fallbackRender={({ error }) => (
        <ChatViewError error={error} conversationsHref={conversationsHref} />
      )}
    >
      <ChatViewBody
        conversationId={conversationId}
        initialMessages={messagesQuery.data?.messages ?? []}
        turnInFlight={messagesQuery.data?.turnInFlight ?? false}
        resumable={resumable}
        strategy={strategy}
        siteId={siteId}
        assistantId={assistantId}
      />
    </ErrorBoundary>
  );
}

function ChatViewBody({
  conversationId,
  initialMessages,
  turnInFlight,
  resumable,
  strategy,
  siteId,
  assistantId,
}: {
  conversationId: string;
  initialMessages: UIMessage[];
  turnInFlight: boolean;
  resumable: boolean;
  strategy: Strategy | null;
  siteId: string;
  assistantId: string;
}) {
  const { runtime, chat } = useChatRuntime({
    conversationId,
    resume: resumable,
    turnInFlight,
    initialMessages,
    ...(resumable && {
      refetchSnapshot: () => assistantClient.snapshot(conversationId),
    }),
    assistantId,
  });
  const source = useOwnerRailSource({ conversationId, strategy, siteId });
  const [activeTab, setActiveTab] = useState<WorkspaceTab>("conversation");
  const hasStrategy = strategy !== null && strategy.steps.length > 0;
  const effectiveTab: WorkspaceTab = hasStrategy ? activeTab : "conversation";
  const selectedConversationId = useSelectedStepStore((s) => s.conversationId);
  const selectedStepIds = useSelectedStepStore((s) => s.stepIds);
  const selectedStep =
    hasStrategy &&
    selectedConversationId === conversationId &&
    selectedStepIds.length === 1
      ? (strategy.steps.find((step) => step.id === selectedStepIds[0]) ?? null)
      : null;
  const activeResultStepId = selectedStep?.wdkStepId ?? null;
  const activeStepLabel =
    selectedStep !== null
      ? (selectedStep.displayName ?? selectedStep.searchName ?? null)
      : null;
  const stepSelection = useStrategyStepSelection({
    conversationId,
    steps: strategy?.steps ?? [],
    rootStepId: strategy?.rootStepId,
    enabled: hasStrategy,
  });
  const [clearedEmpty, setClearedEmpty] = useState(false);
  if (
    !resumable &&
    initialMessages.length === 0 &&
    strategy === null &&
    !clearedEmpty
  ) {
    setClearedEmpty(true);
    queueMicrotask(() => {
      useRightRailStore.getState().closePanel();
    });
  }
  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ChatHelpersProvider value={chat}>
        <div className="relative flex min-h-0 min-w-0 flex-1">
          <div className="relative flex min-h-0 min-w-0 flex-1 flex-col bg-card">
            <RailToggle source={source} title={strategy?.name ?? null} />
            {hasStrategy && (
              <WorkspaceTabs
                activeTab={effectiveTab}
                onChange={setActiveTab}
                activeStepLabel={activeStepLabel}
              />
            )}
            <div
              className={cn(
                "flex min-h-0 flex-1 flex-col",
                effectiveTab !== "conversation" && "hidden",
              )}
            >
              <ChatThread conversationId={conversationId} assistantId={assistantId} />
            </div>
            {effectiveTab === "results" && (
              <GeneResultsTab
                conversationId={conversationId}
                siteId={siteId}
                stepId={activeResultStepId}
              />
            )}
            {effectiveTab === "genome" && (
              <GenomeViewTab
                conversationId={conversationId}
                siteId={siteId}
                stepId={activeResultStepId}
              />
            )}
            {hasStrategy && (
              <SiteDatasetUrlProvider siteId={siteId}>
                <StrategyBottomDrawer
                  strategy={strategy}
                  conversationId={conversationId}
                  activeStepLabel={activeStepLabel}
                  {...(stepSelection !== undefined && { stepSelection })}
                />
              </SiteDatasetUrlProvider>
            )}
          </div>
          <RightRail source={source} />
        </div>
      </ChatHelpersProvider>
    </AssistantRuntimeProvider>
  );
}
