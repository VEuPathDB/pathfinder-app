"use client";

import { useAuiState } from "@assistant-ui/react";
import type {
  KnownDataPartKind,
  ResultLine as ResultLineData,
} from "@strategist/shared";
import { exportTheResult } from "@strategist/shared/generated/hooks/useExportTheResult";
import { resultLineSchema } from "@strategist/shared/generated/zod/resultLineSchema";
import { Fragment, type ReactElement } from "react";
import { toast } from "sonner";

import { toUserMessage } from "@/lib/api/errors";

import { triggerDownload } from "../../download";
import { protocolPart, type StructuralPart } from "../../parts";
import { useReadOnlyThread } from "../../readOnlyThread";
import { useConversationId } from "../../useConversationId";

const RESULT_LINE_KIND: KnownDataPartKind = "data-result-line";

function lastLine(content: readonly StructuralPart[]): ResultLineData | null {
  const last = content
    .filter((each) => protocolPart(each).type === RESULT_LINE_KIND)
    .at(-1);
  return last === undefined
    ? null
    : (resultLineSchema.safeParse(last.data).data ?? null);
}

async function downloadTheResult(conversationId: string): Promise<void> {
  try {
    const report = await exportTheResult(conversationId, { format: "csv" });
    triggerDownload(report.url);
  } catch (error) {
    toast.error(toUserMessage(error, "The site did not make the file."));
  }
}

function DownloadButton({ conversationId }: { conversationId: string }): ReactElement {
  return (
    <button
      type="button"
      onClick={() => void downloadTheResult(conversationId)}
      className="font-medium text-primary underline-offset-2 hover:underline"
    >
      Download CSV
    </button>
  );
}

export function ResultLine({ data }: { data: ResultLineData }): ReactElement {
  const conversationId = useConversationId();
  const readOnly = useReadOnlyThread();
  const size = data.size === null ? null : <span>{data.size}</span>;
  const download =
    readOnly || conversationId === null ? null : (
      <DownloadButton conversationId={conversationId} />
    );
  const site = (
    <a
      href={data.url}
      target="_blank"
      rel="noreferrer"
      className="font-medium text-primary underline-offset-2 hover:underline"
    >
      {`Open on ${data.siteName}`}
    </a>
  );
  const pieces = Object.entries({ size, download, site }).filter(
    (entry): entry is [string, ReactElement] => entry[1] !== null,
  );
  return (
    <p data-testid="result-line" className="mt-3 px-2 text-xs text-muted-foreground">
      {pieces.map(([name, piece], index) => (
        <Fragment key={name}>
          {index > 0 ? " · " : null}
          {piece}
        </Fragment>
      ))}
    </p>
  );
}

export function ResultLineUnderReply(): ReactElement | null {
  const content = useAuiState((s) => s.message.content);
  const data = lastLine(content);
  return data === null ? null : <ResultLine data={data} />;
}
