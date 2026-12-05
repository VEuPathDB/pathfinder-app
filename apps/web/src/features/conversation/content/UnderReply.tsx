"use client";

import type { ReactElement } from "react";

import { TraceUnderReply } from "../thread/Trace";
import { FollowUpsUnderReply } from "./parts/DataFollowUps";
import { GenePreviewUnderReply } from "./parts/GenePreview";

export function UnderReply(): ReactElement {
  return (
    <>
      <GenePreviewUnderReply />
      <TraceUnderReply />
      <FollowUpsUnderReply />
    </>
  );
}
