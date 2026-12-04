"use client";

import type { ReactElement } from "react";

import { FollowUpsUnderReply } from "./parts/DataFollowUps";
import { GenePreviewUnderReply } from "./parts/GenePreview";

export function UnderReply(): ReactElement {
  return (
    <>
      <FollowUpsUnderReply />
      <GenePreviewUnderReply />
    </>
  );
}
