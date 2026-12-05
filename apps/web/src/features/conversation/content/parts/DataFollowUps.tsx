"use client";

import { useAuiState } from "@assistant-ui/react";
import type { FollowUpRow, FollowUpRows, KnownDataPartKind } from "@strategist/shared";
import { followUpRowSchema } from "@strategist/shared/generated/zod/followUpRowSchema";
import { followUpRowsSchema } from "@strategist/shared/generated/zod/followUpRowsSchema";
import { CornerDownRight } from "lucide-react";
import type { ReactElement } from "react";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { countNoun } from "@/lib/utils/countNoun";
import { useThreadModeStore } from "@/state/useThreadModeStore";

import { useThreadMode } from "../../composer/threadMode";
import { protocolPart, type StructuralPart } from "../../parts";
import { useReadOnlyThread } from "../../readOnlyThread";
import { clickedRowRequest } from "../../runtime/buildRequestBody";
import { useChatHelpers } from "../../runtime/chatHelpersContext";
import { useConversationId } from "../../useConversationId";
import { openCards } from "./cardAnswers";
import { type RowSwitch, rowSwitch } from "./rowSwitch";

const FOLLOW_UPS_KIND: KnownDataPartKind = "data-follow-ups";

const storedRowsSchema = z.object({
  rows: z.array(z.unknown()).default([]),
  issued: z.unknown(),
});

function lastFollowUps(content: readonly StructuralPart[]): FollowUpRows | null {
  const last = content
    .filter((each) => protocolPart(each).type === FOLLOW_UPS_KIND)
    .at(-1);
  if (last === undefined) return null;
  const stored = storedRowsSchema.safeParse(last.data);
  if (!stored.success) return null;
  const rows = stored.data.rows.filter(
    (row) => followUpRowSchema.safeParse(row).success,
  );
  return followUpRowsSchema.safeParse({ ...stored.data, rows }).data ?? null;
}

function RowCount({ count }: { count: number }): ReactElement {
  return (
    <span
      data-testid="follow-up-count"
      className="shrink-0 text-xs tabular-nums text-muted-foreground"
    >
      {count.toLocaleString()} {countNoun("gene", count)}
    </span>
  );
}

function Row({
  row,
  switched,
  clickable,
  onClick,
}: {
  row: FollowUpRow;
  switched: RowSwitch | null;
  clickable: boolean;
  onClick: () => void;
}): ReactElement {
  return (
    <li>
      <Button
        type="button"
        variant="ghost"
        size="sm"
        disabled={!clickable}
        onClick={onClick}
        className="h-auto w-full items-start justify-start gap-2 px-2 py-1.5 text-left font-normal whitespace-normal"
      >
        <CornerDownRight
          data-testid="follow-up-arrow"
          className="mt-0.5 size-3.5 text-muted-foreground"
          aria-hidden
        />
        <span className="min-w-0 flex-1">
          {row.label}
          {switched?.note == null ? null : (
            <>
              {" "}
              <span
                data-testid="follow-up-switch"
                className="text-xs text-muted-foreground"
              >
                ({switched.note})
              </span>
            </>
          )}
          {row.actionWords == null || row.actionWords === row.label ? null : (
            <span
              data-testid="follow-up-action"
              className="block text-xs text-muted-foreground"
            >
              {row.actionWords}
            </span>
          )}
        </span>
        {row.count == null ? null : <RowCount count={row.count} />}
      </Button>
    </li>
  );
}

export function DataFollowUps({ data }: { data: FollowUpRows }): ReactElement | null {
  const isLast = useAuiState((s) => s.message.isLast);
  const isRunning = useAuiState((s) => s.thread.isRunning);
  const chat = useChatHelpers();
  const readOnly = useReadOnlyThread();
  const conversationId = useConversationId();
  const setMode = useThreadModeStore((s) => s.setMode);
  const mode = useThreadMode(conversationId);
  const rows = data.rows ?? [];
  if (rows.length === 0) return null;
  const clickable =
    isLast && !isRunning && !readOnly && openCards(chat.messages).length === 0;
  return (
    <ul data-testid="follow-ups" aria-label="Next steps" className="mt-3 space-y-0.5">
      {rows.map((row) => {
        const switched = rowSwitch(mode, row.kind);
        return (
          <Row
            key={row.id}
            row={row}
            switched={switched}
            clickable={clickable}
            onClick={() => {
              if (switched !== null && conversationId !== null) {
                setMode(conversationId, switched.mode);
              }
              void chat.sendMessage({ text: row.label }, clickedRowRequest(row.id));
            }}
          />
        );
      })}
    </ul>
  );
}

export function FollowUpsUnderReply(): ReactElement | null {
  const content = useAuiState((s) => s.message.content);
  const data = lastFollowUps(content);
  return data === null ? null : <DataFollowUps data={data} />;
}
