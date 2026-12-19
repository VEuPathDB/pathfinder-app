"use client";

import { useRouter } from "next/navigation";
import type { EdaAnalysisState } from "@strategist/shared";

import { Button } from "@/components/ui/button";
import { Figure } from "@/features/conversation/thread/Figure";
import { useConversationId } from "@/features/conversation/useConversationId";
import { OpenInSiteLink } from "@/lib/components/OpenInSiteLink";
import { studyTabUrl } from "@/lib/routes";
import { useHydrateEdaPart } from "@/state/eda";

import { useChatHelpers } from "../../runtime/chatHelpersContext";
import { isNewestAnalysisState } from "./analysisStateParts";
import { useReadOnlyThread } from "../../readOnlyThread";
import { entityCountCaption } from "./entityCounts";

const SUBDUED = "text-xs text-foreground/75";

export function DataEdaAnalysisState({ data }: { data: EdaAnalysisState }) {
  useHydrateEdaPart({ kind: "analysis-state", data });
  const conversationId = useConversationId();
  const readOnly = useReadOnlyThread();
  const chat = useChatHelpers();
  const hiddenFilters = data.numFilters - data.filterSummaries.length;
  // The thread keeps one card per analysis: the newest. Older statements
  // yield to it; the plots between them keep their own study captions.
  if (!isNewestAnalysisState(chat.messages, data)) return null;

  return (
    <Figure
      testId="data-eda-analysis-state"
      title={data.studyDisplayName.length > 0 ? data.studyDisplayName : data.datasetId}
      caption={entityCountCaption(data.entityCounts)}
      action={
        <span className="flex shrink-0 items-center gap-1">
          {data.analysisUrl != null ? (
            <OpenInSiteLink
              href={data.analysisUrl}
              siteId={data.siteId}
              opens="analysis"
            />
          ) : null}
          {conversationId !== null && !readOnly ? (
            <OpenEdaTab conversationId={conversationId} />
          ) : null}
        </span>
      }
    >
      <div className="overflow-hidden rounded-md border border-border/60 bg-background">
        <div className="flex flex-wrap items-center justify-between gap-2 bg-muted/40 px-3 py-1.5">
          <span className="min-w-0 truncate text-xs font-medium text-foreground">
            {data.displayName}
          </span>
          <span className="rounded-full bg-muted px-2 py-0.5 text-xs font-medium text-foreground/80 tabular-nums">
            {`${data.numComputations.toLocaleString()} ${data.numComputations === 1 ? "computation" : "computations"}`}
          </span>
        </div>
        <div className="p-3">
          {data.filterSummaries.length > 0 ? (
            <div className="flex flex-wrap gap-1.5">
              {data.filterSummaries.map((summary, index) => (
                <span
                  key={index}
                  data-testid={`data-eda-filter-chip-${String(index)}`}
                  className="rounded-full border border-border/60 bg-muted/50 px-2.5 py-0.5 text-xs text-foreground"
                >
                  {summary}
                </span>
              ))}
            </div>
          ) : (
            <div className={SUBDUED}>No filters yet</div>
          )}
          {hiddenFilters > 0 ? (
            <div data-testid="data-eda-filter-overflow" className={`mt-1.5 ${SUBDUED}`}>
              {`${hiddenFilters.toLocaleString()} more ${hiddenFilters === 1 ? "filter" : "filters"}`}
            </div>
          ) : null}
        </div>
      </div>
    </Figure>
  );
}

function OpenEdaTab({ conversationId }: { conversationId: string }) {
  const router = useRouter();
  return (
    <Button
      type="button"
      variant="ghost"
      size="sm"
      className="h-7 shrink-0 px-2 text-xs"
      onClick={() => router.push(studyTabUrl(conversationId))}
    >
      Open study
    </Button>
  );
}
