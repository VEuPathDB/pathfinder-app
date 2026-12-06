import type { ModelProvider } from "@strategist/shared";
import { leadUsagePayloadSchema } from "@strategist/shared/generated/zod/leadUsagePayloadSchema";
import { turnStatusPayloadSchema } from "@strategist/shared/generated/zod/turnStatusPayloadSchema";

import { isLocalProvider, parseModelString } from "@/lib/models/providerMeta";

import { protocolPart, type StructuralPart } from "../parts";

function kindOf(part: StructuralPart): string {
  return part.type === "data" && part.name?.startsWith("data-") === true
    ? part.name
    : protocolPart(part).type;
}

function modelSaid(part: StructuralPart): string | null {
  switch (kindOf(part)) {
    case "data-turn-status":
      return turnStatusPayloadSchema.safeParse(part.data).data?.model ?? null;
    case "data-lead-usage":
      return leadUsagePayloadSchema.safeParse(part.data).data?.modelId ?? null;
    default:
      return null;
  }
}

export function turnModelOf(parts: readonly StructuralPart[]): string | null {
  const named = parts.map(modelSaid).filter((model) => model !== null && model !== "");
  return named.at(-1) ?? null;
}

export function shownProvider(model: string | null): ModelProvider | null {
  if (model === null) return null;
  const { provider } = parseModelString(model);
  return provider === null || isLocalProvider(provider) ? null : provider;
}
