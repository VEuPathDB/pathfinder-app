"use client";

import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/button";
import { chatUrl } from "@/lib/routes";
import { useEdaStore } from "@/state/eda";
import { useSessionStore } from "@/state/useSessionStore";

import { exportStepMessage } from "./exportStepMessage";

export function ExportStepButton({
  conversationId,
  showBlockedNote = true,
}: {
  conversationId: string;
  showBlockedNote?: boolean;
}) {
  const router = useRouter();
  const analysis = useEdaStore((s) => s.analysis);
  const volcano = useEdaStore((s) => s.viz["volcano"]);
  const thresholds = useEdaStore((s) => s.volcanoThresholds);
  const submit = useSessionStore((s) => s.setPendingUserSubmission);
  const canExportRows = analysis?.canExportRows === true;
  const message = exportStepMessage(analysis, volcano, thresholds);
  const blockedReason = !canExportRows
    ? "This study cannot export genes as a step."
    : message === null
      ? "Add a filter or run a comparison to export a step."
      : null;

  const button = (
    <Button
      type="button"
      size="sm"
      disabled={blockedReason !== null}
      title={blockedReason ?? undefined}
      onClick={() => {
        if (message === null) return;
        submit({ conversationId, content: message });
        router.push(chatUrl(conversationId));
      }}
    >
      Export as step
    </Button>
  );

  if (!showBlockedNote) return button;

  return (
    <div className="flex flex-col items-end gap-1">
      {button}
      {blockedReason !== null ? (
        <p data-testid="eda-export-blocked" className="text-xs text-foreground/75">
          {blockedReason}
        </p>
      ) : null}
    </div>
  );
}
