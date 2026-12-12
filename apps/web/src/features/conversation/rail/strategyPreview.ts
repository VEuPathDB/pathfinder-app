import type {
  DraftSnapshot,
  StepMark,
  Strategy,
  StrategyChange,
} from "@strategist/shared";
import { draftSnapshotSchema } from "@strategist/shared/generated/zod/draftSnapshotSchema";
import type { UIMessage } from "ai";

export function latestDraftSnapshot(
  messages: readonly UIMessage[],
): DraftSnapshot | null {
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

export function previewModelOf(
  change: StrategyChange,
  base: Strategy | null,
  siteId: string,
  conversationId: string,
): { strategy: Strategy; marks: ReadonlyMap<string, StepMark> } {
  const rawSteps = change.steps ?? [];
  const baseById = new Map((base?.steps ?? []).map((step) => [step.id, step]));
  const steps = rawSteps.map((step) => {
    const hasParams = Object.keys(step.parameters ?? {}).length > 0;
    const liveParams = baseById.get(step.id)?.parameters;
    const parameters = hasParams
      ? step.parameters
      : step.mark === "kept" && liveParams !== undefined
        ? liveParams
        : undefined;
    return parameters !== undefined ? { ...step, parameters } : step;
  });
  return {
    strategy: {
      id: base?.id ?? conversationId,
      name: base?.name ?? "Turn preview",
      siteId: base?.siteId ?? siteId,
      recordType: base?.recordType ?? "transcript",
      steps,
      rootStepId: change.rootStepId ?? null,
      isSaved: false,
      createdAt: base?.createdAt ?? "",
      updatedAt: base?.updatedAt ?? "",
    },
    marks: new Map(rawSteps.map((step) => [step.id, step.mark])),
  };
}
