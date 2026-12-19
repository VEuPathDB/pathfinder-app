"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { toast } from "sonner";
import { siteShortName, type EdaAnalysisState } from "@strategist/shared";

import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { conversationEdaOptions, patchConversationEda } from "@/features/eda/api";
import { toUserMessage } from "@/lib/api/errors";
import { OpenInSiteLink } from "@/lib/components/OpenInSiteLink";
import { chatUrl } from "@/lib/routes";
import { useEdaStore } from "@/state/eda";

import { ExportStepButton } from "./ExportStepButton";
import { exportStepMessage } from "./exportStepMessage";
import { StudyPicker } from "./StudyPicker";
import { ComparisonSummary } from "./cells/ComparisonSummary";
import { SubsetSummary } from "./cells/SubsetSummary";
import { VizCell } from "./cells/VizCell";

const READ_FAILED = "Could not read the study";
const CLOSE_FAILED = "Could not close the analysis";

export interface EdaWorkbenchProps {
  siteId: string;
  conversationId: string;
}

export function EdaWorkbench({ siteId, conversationId }: EdaWorkbenchProps) {
  const queryClient = useQueryClient();
  const options = conversationEdaOptions(conversationId);
  const bindingQuery = useQuery({ ...options, meta: { shownInline: true } });
  const analysis = useEdaStore((s) => s.analysis);
  const volcano = useEdaStore((s) => s.viz["volcano"]);
  const volcanoThresholds = useEdaStore((s) => s.volcanoThresholds);
  const applyAnalysisState = useEdaStore((s) => s.applyAnalysisState);

  const [hydratedKey, setHydratedKey] = useState(conversationId);
  const [hydrated, setHydrated] = useState<EdaAnalysisState | null>(null);
  const fetched = bindingQuery.data?.analysis ?? null;
  if (hydratedKey !== conversationId) {
    setHydratedKey(conversationId);
    setHydrated(null);
    queueMicrotask(() => {
      useEdaStore.getState().reset();
    });
  } else if (bindingQuery.isSuccess && fetched === null && analysis !== null) {
    queueMicrotask(() => {
      useEdaStore.getState().reset();
    });
  } else if (fetched !== null && hydrated !== fetched) {
    setHydrated(fetched);
    queueMicrotask(() => applyAnalysisState(fetched));
  }

  const unbind = useMutation({
    mutationFn: () => patchConversationEda(conversationId, { action: "unbind" }),
    onSuccess: (response) => {
      queryClient.setQueryData(options.queryKey, { analysis: response.analysis });
      useEdaStore.getState().reset();
    },
    onError: (error) => {
      toast.error(toUserMessage(error, CLOSE_FAILED));
    },
  });

  const exportBlockedReason =
    analysis === null
      ? null
      : analysis.canExportRows !== true
        ? "This study cannot export genes as a step."
        : exportStepMessage(analysis, volcano, volcanoThresholds) === null
          ? "Add a filter or run a comparison to export a step."
          : null;
  const hasDistinctSubtitle =
    analysis !== null &&
    analysis.displayName !== "" &&
    analysis.displayName !== analysis.studyDisplayName;
  const hasSubBar =
    analysis !== null &&
    (analysis.analysisUrl !== null ||
      hasDistinctSubtitle ||
      exportBlockedReason !== null);

  return (
    <div data-testid="eda-workbench" className="flex h-full min-h-0 flex-col">
      <header
        data-testid="eda-workbench-header"
        className="sticky top-0 z-10 flex shrink-0 flex-col border-b border-border bg-card"
      >
        <div className="flex h-12 items-center justify-between gap-3 px-4">
          <div className="flex min-w-0 items-center gap-2">
            <Button asChild variant="ghost" size="sm" className="shrink-0 gap-1.5">
              <Link href={chatUrl(conversationId)}>
                <ArrowLeft className="size-4" aria-hidden />
                <span className="text-xs">Back to conversation</span>
              </Link>
            </Button>
            <div className="h-5 w-px shrink-0 bg-border" aria-hidden />
            <WorkbenchTitle
              studyDisplayName={analysis?.studyDisplayName ?? ""}
              bound={analysis !== null}
            />
          </div>
          {analysis !== null ? (
            <div className="flex shrink-0 items-center gap-2">
              {analysis.analysisUrl !== null ? (
                <OpenInSiteLink
                  href={analysis.analysisUrl}
                  siteId={analysis.siteId}
                  opens="analysis"
                />
              ) : null}
              <Button
                type="button"
                size="sm"
                variant="ghost"
                disabled={unbind.isPending}
                onClick={() => unbind.mutate()}
              >
                Change study
              </Button>
              <ExportStepButton
                conversationId={conversationId}
                showBlockedNote={false}
              />
            </div>
          ) : null}
        </div>
        {hasSubBar ? (
          <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-4 gap-y-1 border-t border-border/50 bg-muted/30 px-4 py-1.5 text-xs text-muted-foreground">
            <div className="flex min-w-0 items-center gap-2">
              {hasDistinctSubtitle ? (
                <span
                  data-testid="eda-workbench-subtitle"
                  className="truncate font-medium text-foreground/80"
                >
                  {analysis.displayName}
                </span>
              ) : null}
              {hasDistinctSubtitle && analysis.analysisUrl !== null ? (
                <span aria-hidden className="text-border">
                  |
                </span>
              ) : null}
              {analysis.analysisUrl !== null ? (
                <span className="min-w-0 truncate">
                  {`Edit on ${siteShortName(analysis.siteId)}; this tab shows what the site holds.`}
                </span>
              ) : null}
            </div>
            {exportBlockedReason !== null ? (
              <p
                data-testid="eda-export-blocked"
                className="shrink-0 text-xs text-muted-foreground"
              >
                {exportBlockedReason}
              </p>
            ) : null}
          </div>
        ) : null}
      </header>
      <div className="flex flex-1 flex-col gap-4 overflow-y-auto p-4">
        <WorkbenchBody
          siteId={siteId}
          conversationId={conversationId}
          analysisId={analysis?.analysisId ?? null}
          compared={analysis?.compute != null}
          isPending={bindingQuery.isPending}
          error={bindingQuery.error}
          onRetry={() => void bindingQuery.refetch()}
          onUnbind={() => unbind.mutate()}
          unbindPending={unbind.isPending}
        />
      </div>
    </div>
  );
}

function WorkbenchTitle({
  studyDisplayName,
  bound,
}: {
  studyDisplayName: string;
  bound: boolean;
}) {
  if (!bound) {
    return <span className="truncate text-sm font-medium">No study selected</span>;
  }
  return (
    <span data-testid="eda-workbench-title" className="truncate text-sm font-medium">
      {studyDisplayName}
    </span>
  );
}

function WorkbenchBody({
  siteId,
  conversationId,
  analysisId,
  compared,
  isPending,
  error,
  onRetry,
  onUnbind,
  unbindPending,
}: {
  siteId: string;
  conversationId: string;
  analysisId: string | null;
  compared: boolean;
  isPending: boolean;
  error: unknown;
  onRetry: () => void;
  onUnbind: () => void;
  unbindPending: boolean;
}) {
  if (error != null) {
    return (
      <div
        data-testid="eda-binding-error"
        className="rounded-md border border-border/60 bg-background p-3.5 text-sm text-destructive"
      >
        <p>{toUserMessage(error, READ_FAILED)}</p>
        <div className="mt-2 flex items-center gap-2">
          <Button type="button" size="sm" variant="outline" onClick={onRetry}>
            Retry
          </Button>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={unbindPending}
            onClick={onUnbind}
          >
            Open a different study
          </Button>
        </div>
      </div>
    );
  }
  if (isPending) {
    return (
      <div className="flex justify-center py-8">
        <Spinner className="size-5" />
      </div>
    );
  }
  if (analysisId === null) {
    return <StudyPicker siteId={siteId} conversationId={conversationId} />;
  }
  // A switch of analysis remounts the cells, so each reads its own analysis.
  return (
    <div key={analysisId} className="flex flex-col gap-4">
      <SubsetSummary />
      <ComparisonSummary />
      {compared ? <VizCell siteId={siteId} conversationId={conversationId} /> : null}
    </div>
  );
}
