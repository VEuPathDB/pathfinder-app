/**
 * @vitest-environment jsdom
 */
import { describe, expect, it, vi } from "vitest";
import type { UIMessage } from "ai";
import {
  reduceSnapshot,
  threadUsage,
  type MessagePart,
} from "@veupathdb/assistant-client";
import type { DataLeadUsagePayload } from "@strategist/shared";

import type { TraceUsageView } from "@/features/conversation/thread/turnUsage";
import { formatCost, formatTokens } from "@/features/conversation/usageFormat";
import recordedTurn from "./__fixtures__/recordedTurn.json";

import { turnUsageOf } from "./thread/turnUsage";
import { DEFAULT_MODEL } from "@/lib/models/__fixtures__/models";

vi.mock("sonner", () => ({
  toast: { error: vi.fn(), success: vi.fn(), message: vi.fn() },
  Toaster: () => null,
}));

/** The recorded turn's usage, as the wire reported it. */
const RECORDED_TOKENS = 41_800;
const RECORDED_COST = 0.0131;

function recordedParts(): MessagePart[] {
  const assistant = reduceSnapshot(recordedTurn as unknown[]).find(
    (message) => message.role === "assistant",
  );
  if (assistant === undefined) throw new Error("the recorded turn holds no message");
  return assistant.parts;
}

function assistantMessage(id: string, parts: MessagePart[]): UIMessage {
  return { id, role: "assistant", parts };
}

function leadUsagePart(payload: DataLeadUsagePayload): MessagePart {
  return { type: "data-lead-usage", id: "lead-usage", data: payload };
}

/** The per-turn chip's numbers. The chip draws nothing without lead usage. */
function chipUsage(parts: MessagePart[]): TraceUsageView {
  const usage = turnUsageOf(parts);
  if (usage === null) throw new Error("the parts carry no lead usage");
  return usage;
}

function secondTurnParts(): MessagePart[] {
  return [leadUsagePart({ modelId: DEFAULT_MODEL.id, tokens: 3_000, costUsd: "0.05" })];
}

describe("usage reconciliation", () => {
  it("reads one message's parts to the same tokens and cost on both surfaces", () => {
    const parts = recordedParts();
    const chip = chipUsage(parts);
    const footer = threadUsage([assistantMessage("m1", parts)]);

    expect(chip.tokens).toBe(RECORDED_TOKENS);
    expect(footer.total.tokens).toBe(chip.tokens);
    expect(Number(chip.costUsd)).toBe(footer.total.costUsd);
    expect(footer.total.costUsd).toBeCloseTo(RECORDED_COST, 12);
  });

  it("prints the same formatted token and cost strings on both surfaces", () => {
    const parts = recordedParts();
    const chip = chipUsage(parts);
    const footer = threadUsage([assistantMessage("m1", parts)]);

    expect(formatTokens(chip.tokens)).toBe(formatTokens(footer.total.tokens));
    expect(formatCost(Number(chip.costUsd))).toBe(formatCost(footer.total.costUsd));
    expect(formatTokens(chip.tokens)).toBe("41.8K");
  });

  it("sums the two turns' chips into the footer's conversation total", () => {
    const first = recordedParts();
    const second = secondTurnParts();
    const firstChip = chipUsage(first);
    const secondChip = chipUsage(second);
    const footer = threadUsage([
      assistantMessage("m1", first),
      assistantMessage("m2", second),
    ]);

    expect(secondChip.tokens).toBe(3_000);
    expect(firstChip.tokens + secondChip.tokens).toBe(44_800);
    expect(footer.total.tokens).toBe(firstChip.tokens + secondChip.tokens);
    expect(footer.total.costUsd).toBeCloseTo(
      Number(firstChip.costUsd) + Number(secondChip.costUsd),
      12,
    );
  });
});
