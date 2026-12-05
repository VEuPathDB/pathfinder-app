"use client";

import { useAuiState } from "@assistant-ui/react";
import type { ReactElement } from "react";

import { TurnUsageLine } from "../thread/Trace";
import { FollowUpsUnderReply } from "./parts/DataFollowUps";
import { GenePreviewUnderReply } from "./parts/GenePreview";

export function UnderReply(): ReactElement | null {
  const streaming = useAuiState((s) => s.message.status?.type === "running");
  if (streaming) return null;
  return (
    <>
      <GenePreviewUnderReply />
      <FollowUpsUnderReply />
      <TurnUsageLine />
    </>
  );
}
