"use client";

import { useAuiState } from "@assistant-ui/react";
import type { ReactElement } from "react";

import { TurnUsageLine } from "../thread/Trace";
import { FollowUpsUnderReply } from "./parts/DataFollowUps";
import { GenePreviewUnderReply } from "./parts/GenePreview";
import {
  hasStrategyChange,
  StrategyChangeUnderReply,
} from "./parts/StrategyChangeLine";

export function UnderReply(): ReactElement | null {
  const streaming = useAuiState((s) => s.message.status?.type === "running");
  const changed = useAuiState((s) => hasStrategyChange(s.message.content));
  if (streaming) return null;
  return (
    <>
      {changed ? <StrategyChangeUnderReply /> : <GenePreviewUnderReply />}
      <FollowUpsUnderReply />
      <TurnUsageLine />
    </>
  );
}
