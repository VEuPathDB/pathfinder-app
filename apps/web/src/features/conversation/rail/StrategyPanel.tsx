"use client";

import type { DraftSnapshot, Strategy } from "@strategist/shared";
import type { UIMessage } from "ai";
import { Bookmark, History, RefreshCw, Workflow } from "lucide-react";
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
import { useRightRailStore } from "@/state/useRightRailStore";

import { DraftStrategySection } from "./DraftStrategySection";
import { MemoryFold } from "./MemoryFold";
import { NotesFold } from "./NotesFold";
import { RailEmptyState, RailPanelShell } from "./RailPanelShell";
import type { RailSource } from "./railSource";
import { latestDraftSnapshot, previewModelOf } from "./strategyPreview";
import { WorkingNow } from "./WorkingNow";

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
  const previewRevision = useRightRailStore((s) => s.previewRevision);
  const clearPreviewRevision = useRightRailStore((s) => s.clearPreviewRevision);
  const activePreview =
    previewRevision !== null && previewRevision.conversationId === source.key
      ? previewRevision.change
      : null;
  const preview =
    activePreview !== null
      ? previewModelOf(activePreview, strategy, siteId, source.key)
      : null;
  const shownStrategy = preview?.strategy ?? strategy;
  const hasSteps = shownStrategy != null && shownStrategy.steps.length > 0;
  const wdkUrl = preview === null ? (strategy?.wdkUrl ?? null) : null;
  const draftSnapshot = latestDraftSnapshot(messages);
  const hasDraftSteps =
    preview === null &&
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
        preview === null && hasSteps && actions !== null ? (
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
      {shownStrategy !== null && shownStrategy.steps.length > 0 ? (
        <div className="border-b border-border" data-testid="rail-strategy-panel">
          {activePreview !== null && (
            <div
              data-testid="rail-preview-banner"
              className="flex items-center justify-between gap-2 border-b border-border bg-muted/60 px-4 py-2 text-xs"
            >
              <span className="flex min-w-0 items-center gap-1.5 font-medium text-foreground">
                <History className="size-3.5 shrink-0 text-primary" aria-hidden />
                <span className="truncate">
                  {`Viewing turn · ${activePreview.stepsText}`}
                </span>
              </span>
              <Button
                type="button"
                variant="outline"
                size="xs"
                onClick={clearPreviewRevision}
                className="shrink-0"
              >
                Back to latest
              </Button>
            </div>
          )}
          <div className="flex flex-col gap-2.5 border-b border-border px-4 py-4">
            <Headline strategy={shownStrategy} />
            {actions !== null && wdkUrl != null && wdkUrl !== "" && (
              <div className="flex flex-wrap items-center gap-1.5">
                <OpenInSiteLink href={wdkUrl} siteId={siteId} opens="strategy" />
              </div>
            )}
          </div>
          <motion.div
            key={
              activePreview !== null ? `preview-${activePreview.revisionId}` : "latest"
            }
            initial={activePreview !== null ? { opacity: 0.5, y: 3 } : false}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.14 }}
          >
            <CompactStrategyView
              strategy={shownStrategy}
              showDetails
              {...(preview !== null && { marks: preview.marks })}
              {...(preview === null &&
                actions !== null && {
                  onSaveStep: actions.saveStep,
                  onInsertSavedAt: actions.insertSavedAt,
                  onRemoveOrphans: actions.removeSteps,
                })}
            />
          </motion.div>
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
