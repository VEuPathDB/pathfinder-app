import { turnUsage, type MessagePart } from "@veupathdb/assistant-client";
import { leadUsagePayloadSchema } from "@strategist/shared/generated/zod/leadUsagePayloadSchema";

import { formatCredits } from "@/lib/models/credits";
import { parseModelString } from "@/lib/models/providerMeta";
import { formatTokens } from "@/features/conversation/usageFormat";

const LEAD_USAGE_KIND = "data-lead-usage";
const NO_EFFORT = "none";

export interface TraceUsageView {
  model: string;
  provider: string;
  tokens: number;
  costUsd: string;
  effort?: string;
}

function leadEffortOf(parts: readonly MessagePart[]): string | null {
  for (const part of [...parts].reverse()) {
    if (part.type !== LEAD_USAGE_KIND) continue;
    const parsed = leadUsagePayloadSchema.safeParse(part.data);
    if (!parsed.success) return null;
    const effort = parsed.data.reasoningEffort;
    return effort === undefined || effort === null || effort === NO_EFFORT
      ? null
      : effort;
  }
  return null;
}

export function turnUsageOf(parts: readonly MessagePart[]): TraceUsageView | null {
  const usage = turnUsage(parts);
  if (usage.lead === null) return null;
  const { provider, model } = parseModelString(usage.modelId ?? "");
  if (model === "") return null;
  const effort = leadEffortOf(parts);
  return {
    model,
    provider: provider ?? "",
    tokens: usage.total.tokens,
    costUsd: String(usage.total.costUsd),
    ...(effort === null ? {} : { effort }),
  };
}

export function usageLine(usage: TraceUsageView, ownKey = false): string {
  const model =
    usage.effort === undefined ? usage.model : `${usage.model} (${usage.effort})`;
  if (ownKey) return `${model} - ${formatTokens(usage.tokens)} tokens (your key)`;
  return `${model} - ${formatTokens(usage.tokens)}, ${formatCredits(Number(usage.costUsd))}`;
}
