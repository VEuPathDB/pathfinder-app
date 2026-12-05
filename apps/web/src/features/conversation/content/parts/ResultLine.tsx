"use client";

import { useAuiState } from "@assistant-ui/react";
import type {
  KnownDataPartKind,
  ResultLine as ResultLineData,
} from "@strategist/shared";
import { resultLineSchema } from "@strategist/shared/generated/zod/resultLineSchema";
import type { ReactElement } from "react";
import { protocolPart, type StructuralPart } from "../../parts";
import { useReadOnlyThread } from "../../readOnlyThread";

const RESULT_LINE_KIND: KnownDataPartKind = "data-result-line";

export function lastResultLine(
  content: readonly StructuralPart[],
): ResultLineData | null {
  const last = content
    .filter((each) => protocolPart(each).type === RESULT_LINE_KIND)
    .at(-1);
  return last === undefined
    ? null
    : (resultLineSchema.safeParse(last.data).data ?? null);
}

export function ResultLinks({ data }: { data: ResultLineData }): ReactElement {
  const readOnly = useReadOnlyThread();
  const download = readOnly ? null : (
    <a
      href={data.downloadUrl}
      download
      className="font-medium text-primary underline-offset-2 hover:underline"
    >
      Download CSV
    </a>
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
  return (
    <>
      {download}
      {download === null ? null : " · "}
      {site}
    </>
  );
}

export function ResultLine({ data }: { data: ResultLineData }): ReactElement {
  return (
    <p data-testid="result-line" className="mt-3 px-2 text-xs text-muted-foreground">
      {data.size === null ? null : (
        <>
          <span>{data.size}</span>
          {" · "}
        </>
      )}
      <ResultLinks data={data} />
    </p>
  );
}

export function ResultLineUnderReply(): ReactElement | null {
  const content = useAuiState((s) => s.message.content);
  const data = lastResultLine(content);
  return data === null ? null : <ResultLine data={data} />;
}
