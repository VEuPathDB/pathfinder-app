"use client";

import type { DraftSnapshot, Strategy } from "@strategist/shared";
import { draftSnapshotSchema } from "@strategist/shared/generated/zod/draftSnapshotSchema";
import type { UIMessage } from "ai";
import { Bookmark, RefreshCw, Workflow } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { use } from "react";

import { QueryClientContext, useQuery, type QueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { CompactStrategyView } from "@/features/strategy/graph/components/CompactStrategyView";
import { sitesOptions } from "@/lib/api/sites";
import { AnimatedCount } from "@/lib/components/AnimatedCount";
import { OpenInSiteLink } from "@/lib/components/OpenInSiteLink";
import { useEntrance } from "@/lib/motion";
import { siteAppUrl } from "@/lib/sites/siteAppUrl";
import { countNoun } from "@/lib/utils/countNoun";

import { DraftStrategySection } from "./DraftStrategySection";
import { MemoryFold } from "./MemoryFold";
import { NotesFold } from "./NotesFold";
import { RailEmptyState, RailPanelShell } from "./RailPanelShell";
import type { RailSource } from "./railSource";
import { WorkingNow } from "./WorkingNow";

function latestDraftSnapshot(messages: readonly UIMessage[]): DraftSnapshot | null {
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    const parts = messages[i]?.parts ?? [];
    for (let j = parts.length - 1; j >= 0; j -= 1) {
      const part = parts[j];
      if (part?.type !== "data-draft-snapshot" || !("data" in part)) continue;
      const parsed = draftSnapshotSchema.safeParse(part.data);
      if (parsed.success) return parsed.data;
    }
  }
  return null;
}

export function StrategyPanel({
  source,
  messages = [],
  isStreaming = false,
}: {
  source: RailSource;
  messages?: readonly UIMessage[];
  isStreaming?: boolean;
}) {
  const { strategy, siteId, activeTasks, owner } = source;
  const actions = owner?.strategy ?? null;
  const hasSteps = strategy != null && strategy.steps.length > 0;
  const wdkUrl = strategy?.wdkUrl ?? null;
  const draftSnapshot = latestDraftSnapshot(messages);
  const hasDraftSteps =
    draftSnapshot !== null &&
    draftSnapshot.committed !== true &&
    (draftSnapshot.steps?.length ?? 0) > 0 &&
    (isStreaming || !hasSteps);
  const slide = useEntrance({
    initial: { height: 0, opacity: 0 },
    exit: { height: 0, opacity: 0 },
    transition: { type: "spring", stiffness: 420, damping: 40 },
  });

  return (
    <RailPanelShell
      title="Strategy"
      headerActions={
        hasSteps && actions !== null ? (
          <div className="flex items-center gap-1">
            <Button
              data-testid="rail-strategy-refresh"
              type="button"
              variant="ghost"
              size="icon-sm"
              disabled={actions.refresh.pending}
              onClick={actions.refresh.run}
              aria-label="Refresh step counts"
              title="Refresh step counts"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${actions.refresh.pending ? "animate-spin" : ""}`}
                aria-hidden
              />
            </Button>
          </div>
        ) : null
      }
    >
      <AnimatePresence initial={false}>
        {activeTasks.length > 0 && (
          <motion.div
            key="working"
            {...slide}
            animate={{ height: "auto", opacity: 1 }}
            className="overflow-hidden"
          >
            <WorkingNow tasks={activeTasks} />
          </motion.div>
        )}
      </AnimatePresence>
      {hasDraftSteps && (
        <SiteAwareDraftSection
          siteId={siteId}
          snapshot={draftSnapshot}
          isStreaming={isStreaming}
        />
      )}
      {hasSteps ? (
        <div className="border-b border-border" data-testid="rail-strategy-panel">
          <div className="flex flex-col gap-2.5 border-b border-border px-4 py-4">
            <Headline strategy={strategy} />
            {actions !== null && wdkUrl != null && wdkUrl !== "" && (
              <div className="flex flex-wrap items-center gap-1.5">
                <OpenInSiteLink href={wdkUrl} siteId={siteId} opens="strategy" />
              </div>
            )}
          </div>
          <CompactStrategyView
            strategy={strategy}
            showDetails
            {...(actions !== null && {
              onSaveStep: actions.saveStep,
              onInsertSavedAt: actions.insertSavedAt,
              onRemoveOrphans: actions.removeSteps,
            })}
          />
        </div>
      ) : !hasDraftSteps ? (
        <div className="border-b border-border py-8">
          <RailEmptyState
            icon={<Workflow className="h-8 w-8" aria-hidden />}
            heading="No strategy built yet"
            description={
              actions === null
                ? "Ask a question to build and check a strategy here."
                : "Ask a question to build and check a strategy here, or start from one you saved."
            }
            {...(actions !== null && {
              action: (
                <Button
                  variant="outline"
                  size="sm"
                  className="h-7 gap-1 px-2 text-xs"
                  onClick={actions.insertSavedAsRoot}
                  data-testid="rail-strategy-insert-saved"
                >
                  <Bookmark className="size-3" aria-hidden />
                  Insert saved strategy
                </Button>
              ),
            })}
          />
        </div>
      ) : null}
      {owner !== null && <NotesFold conversationId={owner.conversationId} />}
      <MemoryFold messages={messages} manageable={owner !== null} />
      {actions?.dialogs}
    </RailPanelShell>
  );
}

function SiteAwareDraftSection({
  siteId,
  snapshot,
  isStreaming,
}: {
  siteId: string;
  snapshot: DraftSnapshot;
  isStreaming: boolean;
}) {
  const queryClient = use(QueryClientContext);
  if (queryClient === undefined) {
    return <DraftStrategySection snapshot={snapshot} isStreaming={isStreaming} />;
  }
  return (
    <DraftSectionWithSites
      queryClient={queryClient}
      siteId={siteId}
      snapshot={snapshot}
      isStreaming={isStreaming}
    />
  );
}

function DraftSectionWithSites({
  queryClient,
  siteId,
  snapshot,
  isStreaming,
}: {
  queryClient: QueryClient;
  siteId: string;
  snapshot: DraftSnapshot;
  isStreaming: boolean;
}) {
  const { data: sites = [] } = useQuery(sitesOptions(), queryClient);
  const currentSite = sites.find((candidate) => candidate.id === siteId);
  const geneUrl =
    currentSite === undefined
      ? undefined
      : (geneId: string) =>
          siteAppUrl(currentSite, `/app/record/gene/${encodeURIComponent(geneId)}`);
  return (
    <DraftStrategySection
      snapshot={snapshot}
      isStreaming={isStreaming}
      {...(geneUrl !== undefined && { geneUrl })}
    />
  );
}

function Headline({ strategy }: { strategy: Strategy }) {
  const root = strategy.steps.find((step) => step.id === strategy.rootStepId) ?? null;
  const size = root?.estimatedSize;
  return (
    <p data-testid="strategy-headline" className="flex items-baseline gap-1.5">
      {typeof size === "number" ? (
        <AnimatedCount
          value={size}
          className="text-2xl font-semibold tracking-tight tabular-nums text-foreground"
        />
      ) : (
        <span className="text-2xl font-semibold text-muted-foreground">...</span>
      )}
      <span className="text-sm text-muted-foreground">
        {countNoun(
          root?.recordType ?? strategy.recordType,
          typeof size === "number" ? size : 2,
        )}
      </span>
    </p>
  );
}
