"use client";

import { AuiIf, ThreadPrimitive } from "@assistant-ui/react";
import { QueryClientContext, useQuery, type QueryClient } from "@tanstack/react-query";
import { getMyQuotaQueryOptions } from "@strategist/shared/generated/hooks/useGetMyQuota";
import { listModelsQueryOptions } from "@strategist/shared/generated/hooks/useListModels";
import { listTiersQueryOptions } from "@strategist/shared/generated/hooks/useListTiers";
import { FolderOpen } from "lucide-react";
import { motion } from "motion/react";
import { use, useState } from "react";

import { siteShortName } from "@strategist/shared";

import { Button } from "@/components/ui/button";
import suggestedQuestions from "@/features/conversation/data/suggestedQuestions.json";
import { OpenWdkStrategyDialog } from "@/features/conversation/openStrategy/OpenWdkStrategyDialog";
import { authStatusOptions } from "@/lib/api/veupathdb-auth";
import {
  DEFAULT_ASSISTANT_ID,
  assistantChoice,
  assistantLabel,
} from "@/lib/assistants";
import { useProviderPayers } from "@/lib/hooks/useProviderPayers";
import {
  formatCreditsCount,
  formatResetDate,
  remainingCredits,
} from "@/lib/models/credits";
import { assistantRoles, rolesPaidByDeployment } from "@/lib/models/payers";
import { useEntrance } from "@/lib/motion";
import { cn } from "@/lib/utils/cn";
import { useSessionStore } from "@/state/useSessionStore";
import { useSettingsStore } from "@/state/useSettingsStore";

type SuggestionsBySite = Record<string, readonly string[] | undefined>;

function suggestionsForSite(siteId: string): readonly string[] {
  const bank = suggestedQuestions as SuggestionsBySite;
  return bank[siteId] ?? bank["veupathdb"] ?? [];
}

const suggestionEase = [0.22, 1, 0.36, 1] as const;

export function ChatEmptyState({ assistantId }: { assistantId: string }) {
  const siteId = useSessionStore((s) => s.selectedSite);
  const [showOpenWdkStrategy, setShowOpenWdkStrategy] = useState(false);
  const choice = assistantChoice(assistantId);
  const isDefaultAssistant = assistantId === DEFAULT_ASSISTANT_ID;
  // The suggestion bank asks for strategies, which only the default assistant
  // builds.
  const suggestions = isDefaultAssistant ? suggestionsForSite(siteId) : [];
  const heading = `${siteShortName(siteId)} Strategist`;
  const headingEntrance = useEntrance({
    initial: { opacity: 0, y: 8 },
    transition: { duration: 0.35, ease: suggestionEase, delay: 0.04 },
  });
  const blurbEntrance = useEntrance({
    initial: { opacity: 0, y: 8 },
    transition: { duration: 0.35, ease: suggestionEase, delay: 0.1 },
  });

  return (
    <AuiIf condition={(s) => s.thread.isEmpty}>
      <div className="@container flex min-h-[55vh] flex-1 flex-col items-center justify-center px-4 py-8 text-center">
        <EmptyStateCredits siteId={siteId} assistantId={assistantId} />
        {assistantId !== DEFAULT_ASSISTANT_ID && (
          <div
            data-testid="chat-assistant-label"
            className="mb-3 rounded-full border border-border/70 bg-muted/50 px-2.5 py-0.5 text-[0.6875rem] font-medium text-muted-foreground"
          >
            {assistantLabel(assistantId)}
          </div>
        )}
        <motion.h1
          {...headingEntrance}
          animate={{ opacity: 1, y: 0 }}
          className="text-2xl font-semibold tracking-tight text-foreground sm:text-3xl"
        >
          {heading}
        </motion.h1>
        {choice !== null && (
          <motion.p
            {...blurbEntrance}
            animate={{ opacity: 1, y: 0 }}
            className="mt-2 max-w-md text-sm leading-relaxed text-muted-foreground"
            data-testid="chat-empty-blurb"
          >
            {choice.blurb(siteShortName(siteId))}
          </motion.p>
        )}

        {suggestions.length > 0 && (
          <div
            data-testid="chat-suggestions"
            className={cn(
              "mt-8 w-full",
              "flex flex-col gap-2.5 pb-1",
              "@xl:grid @xl:auto-rows-fr @xl:grid-cols-2",
            )}
          >
            {suggestions.map((prompt, i) => (
              <SuggestionCard key={prompt} prompt={prompt} index={i} />
            ))}
          </div>
        )}
        {isDefaultAssistant && (
          <div className="mt-4">
            <Button
              data-testid="open-wdk-strategy-button"
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setShowOpenWdkStrategy(true)}
              className="gap-1.5 text-muted-foreground hover:text-foreground"
            >
              <FolderOpen className="size-4" aria-hidden />
              <span>Open a VEuPathDB strategy</span>
            </Button>
          </div>
        )}
      </div>
      {showOpenWdkStrategy && (
        <OpenWdkStrategyDialog
          open
          onOpenChange={setShowOpenWdkStrategy}
          siteId={siteId}
        />
      )}
    </AuiIf>
  );
}

function EmptyStateCredits({
  siteId,
  assistantId,
}: {
  siteId: string;
  assistantId: string;
}) {
  const queryClient = use(QueryClientContext);
  if (queryClient === undefined) return null;
  return (
    <EmptyStateCreditsLoaded
      queryClient={queryClient}
      siteId={siteId}
      assistantId={assistantId}
    />
  );
}

function EmptyStateCreditsLoaded({
  queryClient,
  siteId,
  assistantId,
}: {
  queryClient: QueryClient;
  siteId: string;
  assistantId: string;
}) {
  const { data: authStatus } = useQuery(
    { ...authStatusOptions(siteId), retryOnMount: false },
    queryClient,
  );
  const signedIn = authStatus?.signedIn === true;
  const { data: quota } = useQuery(
    { ...getMyQuotaQueryOptions(), enabled: signedIn },
    queryClient,
  );
  const { data: models } = useQuery(
    { ...listModelsQueryOptions(), enabled: signedIn },
    queryClient,
  );
  const { data: tiers } = useQuery(
    { ...listTiersQueryOptions(), enabled: signedIn },
    queryClient,
  );
  const { payers } = useProviderPayers();
  const picks = useSettingsStore((s) => s.phaseModels);

  if (!signedIn) return null;

  const roles = assistantRoles(tiers?.presets, assistantId);
  const defaults = models?.phaseDefaults ?? {};
  const allOwnKey =
    payers !== undefined &&
    roles.length > 0 &&
    rolesPaidByDeployment(roles, picks, defaults, payers).length === 0;

  if (allOwnKey) {
    return (
      <div
        data-testid="empty-state-credits"
        className="mb-3 inline-flex items-center gap-1.5 rounded-full border border-success/30 bg-success/10 px-3 py-1 text-xs font-medium text-success"
      >
        <span>Using your own API key · Unlimited</span>
      </div>
    );
  }

  if (quota == null) return null;
  const used = Number(quota.usedUsd);
  const limit = Number(quota.limitUsd);
  const share = limit > 0 ? Math.min(used / limit, 1) : 0;
  const remaining = remainingCredits(used, limit);
  const toneClass =
    share >= 1
      ? "border-destructive/30 bg-destructive/10 text-destructive"
      : share >= 0.8
        ? "border-warning/30 bg-warning/10 text-warning"
        : "border-border/70 bg-muted/50 text-foreground/80";

  return (
    <div
      data-testid="empty-state-credits"
      className={cn(
        "mb-3 inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium tabular-nums",
        toneClass,
      )}
    >
      <span>
        {`${formatCreditsCount(remaining)} remaining this month · Resets ${formatResetDate(quota.resetsAt)}`}
      </span>
    </div>
  );
}

function SuggestionCard({ prompt, index }: { prompt: string; index: number }) {
  const entrance = useEntrance({
    initial: { opacity: 0, y: 12 },
    transition: { delay: 0.12 + 0.04 * index, duration: 0.35, ease: suggestionEase },
  });

  return (
    <motion.div {...entrance} animate={{ opacity: 1, y: 0 }} className="h-full min-w-0">
      <ThreadPrimitive.Suggestion
        prompt={prompt}
        send
        className={cn(
          "flex h-full w-full items-start whitespace-normal rounded-xl border border-border/70 bg-muted/45 px-4 py-3",
          "text-left text-[0.8125rem] leading-relaxed text-foreground/85",
          "transition-colors duration-150",
          "hover:border-border hover:bg-muted hover:text-foreground",
          "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        )}
      >
        <span className="line-clamp-3">{prompt}</span>
      </ThreadPrimitive.Suggestion>
    </motion.div>
  );
}
