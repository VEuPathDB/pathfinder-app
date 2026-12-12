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
  const steps = change.steps ?? [];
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
    marks: new Map(steps.map((step) => [step.id, step.mark])),
  };
}
