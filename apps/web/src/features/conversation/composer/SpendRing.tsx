"use client";

import { useQuery } from "@tanstack/react-query";
import { threadUsage } from "@veupathdb/assistant-client";
import { motion } from "motion/react";
import { getMyQuotaQueryOptions } from "@strategist/shared/generated/hooks/useGetMyQuota";
import { listModelsQueryOptions } from "@strategist/shared/generated/hooks/useListModels";
import { listTiersQueryOptions } from "@strategist/shared/generated/hooks/useListTiers";
import { useSearchParams } from "next/navigation";

import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { authStatusOptions } from "@/lib/api/veupathdb-auth";
import { resolveAssistantId } from "@/lib/assistants";
import { useProviderPayers } from "@/lib/hooks/useProviderPayers";
import {
  formatCredits,
  formatCreditsCount,
  formatResetDate,
  remainingCredits,
} from "@/lib/models/credits";
import { assistantRoles, rolesPaidByDeployment } from "@/lib/models/payers";
import { useEntrance } from "@/lib/motion";
import { ASSISTANT_PARAM } from "@/lib/routes";
import { cn } from "@/lib/utils/cn";
import { useConversationDetail } from "@/state/useConversationExists";
import { useSessionStore } from "@/state/useSessionStore";
import { useSettingsStore } from "@/state/useSettingsStore";

import { useChatHelpers } from "../runtime/chatHelpersContext";
import { formatTokens } from "../usageFormat";

const RADIUS = 7;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

export function ringTone(share: number): string {
  if (share >= 1) return "text-destructive";
  if (share >= 0.8) return "text-warning";
  return "text-muted-foreground";
}

function spendLine(tokens: number, costUsd: number, ownKey: boolean): string {
  if (ownKey) return `${formatTokens(tokens)} tokens`;
  return `${formatTokens(tokens)} tokens, ${formatCredits(costUsd)}`;
}

function Row({
  label,
  value,
  testId,
}: {
  label: string;
  value: string;
  testId: string;
}) {
  return (
    <div data-testid={testId} className="flex justify-between gap-4">
      <span className="opacity-70">{label}</span>
      <span className="tabular-nums">{value}</span>
    </div>
  );
}

export function SpendRing() {
  const siteId = useSessionStore((s) => s.selectedSite);
  const searchParams = useSearchParams();
  const chat = useChatHelpers();
  const { data: detail } = useConversationDetail(chat.id);
  const assistantId = resolveAssistantId({
    existing: detail?.assistantId,
    requested: searchParams.get(ASSISTANT_PARAM),
  });
  const { data: authStatus } = useQuery({
    ...authStatusOptions(siteId),
    retryOnMount: false,
  });
  const { data: quota } = useQuery({
    ...getMyQuotaQueryOptions(),
    enabled: authStatus?.signedIn === true,
  });
  const { data: models } = useQuery({
    ...listModelsQueryOptions(),
    enabled: authStatus?.signedIn === true,
  });
  const { data: tiers } = useQuery({
    ...listTiersQueryOptions(),
    enabled: authStatus?.signedIn === true,
  });
  const { payers } = useProviderPayers();
  const picks = useSettingsStore((s) => s.phaseModels);
  const usage = threadUsage(chat.messages);
  const draw = useEntrance({
    initial: { strokeDashoffset: CIRCUMFERENCE },
    transition: { duration: 0.5 },
  });

  const roles = assistantRoles(tiers?.presets, assistantId);
  const defaults = models?.phaseDefaults ?? {};
  const allOwnKey =
    payers !== undefined &&
    roles.length > 0 &&
    rolesPaidByDeployment(roles, picks, defaults, payers).length === 0;

  const spent = usage.total.tokens > 0 || Number(usage.total.costUsd) > 0;
  if (quota == null && !spent && !allOwnKey) return null;

  const used = Number(quota?.usedUsd ?? 0);
  const limit = Number(quota?.limitUsd ?? 0);
  const share = limit > 0 ? Math.min(used / limit, 1) : 0;
  const percent = Math.round(share * 100);
  const remainingLabel = formatCreditsCount(remainingCredits(used, limit));
  const label = allOwnKey
    ? "Using your own API key (unlimited)"
    : quota == null
      ? "This conversation's usage"
      : `Monthly usage ${percent}% (${remainingLabel} remaining)`;

  return (
    <TooltipProvider delayDuration={150}>
      <Tooltip tapToOpen>
        <TooltipTrigger asChild>
          <button
            type="button"
            data-testid="spend-ring"
            aria-label={label}
            className={cn(
              "inline-flex h-8 items-center justify-center gap-1.5 rounded-md px-1.5 transition-colors duration-120 hover:bg-muted max-[900px]:min-h-11",
              allOwnKey ? "text-success" : ringTone(share),
            )}
          >
            {allOwnKey ? (
              <span className="rounded-full bg-success/15 px-2 py-0.5 text-xs font-medium text-success">
                Your key
              </span>
            ) : (
              <>
                <svg viewBox="0 0 20 20" className="size-4 -rotate-90" aria-hidden>
                  <circle
                    cx="10"
                    cy="10"
                    r={RADIUS}
                    fill="none"
                    strokeWidth="2.5"
                    className="stroke-border"
                  />
                  <motion.circle
                    cx="10"
                    cy="10"
                    r={RADIUS}
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2.5"
                    strokeLinecap="round"
                    strokeDasharray={CIRCUMFERENCE}
                    {...draw}
                    animate={{ strokeDashoffset: CIRCUMFERENCE * (1 - share) }}
                  />
                </svg>
                {quota != null && (
                  <span className="text-xs whitespace-nowrap tabular-nums text-muted-foreground">
                    {`${percent}% · ${remainingLabel} remaining`}
                  </span>
                )}
              </>
            )}
          </button>
        </TooltipTrigger>
        <TooltipContent side="top">
          <div className="min-w-48 space-y-1 text-xs">
            <Row
              testId="spend-conversation"
              label="This conversation"
              value={spendLine(
                usage.total.tokens,
                Number(usage.total.costUsd),
                allOwnKey,
              )}
            />
            {allOwnKey && (
              <Row
                testId="spend-own-key-unlimited"
                label="Billing"
                value="Unlimited (your key)"
              />
            )}
            {quota != null && !allOwnKey && (
              <>
                <Row
                  testId="spend-month"
                  label="This month"
                  value={`${formatCredits(used)} of ${formatCredits(limit)}`}
                />
                <Row
                  testId="spend-resets"
                  label="Resets"
                  value={formatResetDate(quota.resetsAt)}
                />
                {quota.ownKeyProviders.length > 0 && (
                  <Row
                    testId="spend-own-keys"
                    label="On your keys"
                    value={`${formatTokens(quota.ownKeyTokens)} tokens (unlimited)`}
                  />
                )}
              </>
            )}
          </div>
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
  );
}
