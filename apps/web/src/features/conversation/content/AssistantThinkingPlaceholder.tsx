"use client";

import { useAuiState } from "@assistant-ui/react";
import type { TurnStatusPayload } from "@strategist/shared/generated/types/TurnStatusPayload";
import { turnStatusPayloadSchema } from "@strategist/shared/generated/zod/turnStatusPayloadSchema";
import { useState } from "react";

import { Shimmer } from "@/components/ai-elements/shimmer";
import { ProviderIcon } from "@/lib/components/ProviderIcon";
import { isLocalProvider, parseModelString } from "@/lib/models/providerMeta";

import type { StructuralPart } from "../parts";
import { currentSeconds, statusLineWith, useNowSeconds } from "./statusClock";

const DEFAULT_LABEL = "Thinking...";

interface StatusCarrier {
  status?: { type: string } | undefined;
  content: readonly StructuralPart[];
}

function turnStatusData(part: StructuralPart): TurnStatusPayload | null {
  const isTurnStatus =
    part.type === "data-turn-status" ||
    (part.type === "data" &&
      (part.name === "turn-status" || part.name === "data-turn-status"));
  if (!isTurnStatus) return null;
  return turnStatusPayloadSchema.safeParse(part.data).data ?? null;
}

// Selectors return primitives so useAuiState's identity check doesn't loop
// (React #185). An empty label withdraws the label before it.
export function selectStatusLabel(m: StatusCarrier | undefined): string | null {
  if (m == null || m.status?.type !== "running") return null;
  const said: string[] = [];
  for (const part of m.content) {
    const data = turnStatusData(part);
    if (data === null) continue;
    if (data.label.length === 0) said.pop();
    else said.push(data.label);
  }
  return said.at(-1) ?? DEFAULT_LABEL;
}

function selectStatusModel(m: StatusCarrier | undefined): string | null {
  if (m == null || m.status?.type !== "running") return null;
  let model: string | null = null;
  for (const part of m.content) {
    const data = turnStatusData(part);
    if (data?.model != null && data.model.length > 0) {
      model = data.model;
    }
  }
  return model;
}

export function selectPartsFingerprint(m: StatusCarrier | undefined): string {
  if (m == null) return "";
  const last = m.content.at(-1);
  const growth =
    last != null && "text" in last && typeof last.text === "string"
      ? last.text.length
      : 0;
  return `${m.content.length}:${last?.type ?? ""}:${growth}`;
}

export function AssistantThinkingPlaceholder() {
  const label = useAuiState((s) => selectStatusLabel(s.message));
  const model = useAuiState((s) => selectStatusModel(s.message));
  const fingerprint = useAuiState((s) => selectPartsFingerprint(s.message));
  const now = useNowSeconds();
  const [seenFingerprint, setSeenFingerprint] = useState(fingerprint);
  const [changedAt, setChangedAt] = useState(currentSeconds);
  if (fingerprint !== seenFingerprint) {
    setSeenFingerprint(fingerprint);
    setChangedAt(currentSeconds());
  }
  if (typeof label !== "string") return null;
  const provider = model !== null ? parseModelString(model).provider : null;
  return (
    <div data-testid="assistant-status" className="flex items-center gap-2 py-0.5">
      {provider !== null && !isLocalProvider(provider) && (
        <ProviderIcon
          provider={provider}
          size={14}
          className="shrink-0 text-muted-foreground"
        />
      )}
      <Shimmer as="span" className="text-sm font-medium" duration={1.2}>
        {statusLineWith(label, now - changedAt)}
      </Shimmer>
    </div>
  );
}
