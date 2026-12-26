"use client";

import type { UIMessage } from "ai";

import { MemoryFold } from "./MemoryFold";
import { NotesFold } from "./NotesFold";
import { RailPanelShell } from "./RailPanelShell";
import type { RailSource } from "./railSource";
import { SiteAwareDraftSection } from "./SiteAwareDraftSection";
import { latestDraftSnapshot } from "./strategyPreview";

export function NotesPanel({
  source,
  messages = [],
  isStreaming = false,
}: {
  source: RailSource;
  messages?: readonly UIMessage[];
  isStreaming?: boolean;
}) {
  const { strategy, siteId, owner } = source;
  const hasSteps = strategy !== null && strategy.steps.length > 0;
  const draftSnapshot = latestDraftSnapshot(messages);
  const hasDraftSteps =
    draftSnapshot !== null &&
    draftSnapshot.committed !== true &&
    (draftSnapshot.steps?.length ?? 0) > 0 &&
    (isStreaming || !hasSteps);

  return (
    <RailPanelShell title="Notes">
      {hasDraftSteps && (
        <SiteAwareDraftSection
          siteId={siteId}
          snapshot={draftSnapshot}
          isStreaming={isStreaming}
        />
      )}
      {owner !== null && (
        <NotesFold conversationId={owner.conversationId} defaultOpen />
      )}
      <MemoryFold messages={messages} manageable={owner !== null} />
    </RailPanelShell>
  );
}
