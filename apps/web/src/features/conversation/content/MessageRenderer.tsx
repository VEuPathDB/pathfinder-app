"use client";

import {
  ActionBarPrimitive,
  ComposerPrimitive,
  MessagePrimitive,
  useAui,
  useAuiState,
  type DataMessagePartComponent,
  type ReasoningMessagePartComponent,
  type TextMessagePartComponent,
  type ThreadMessage,
} from "@assistant-ui/react";
import { MarkdownTextPrimitive } from "@assistant-ui/react-markdown";
import remarkGfm from "remark-gfm";
import { Check, Copy, Pencil, X } from "lucide-react";

import { BranchMessageAction } from "./BranchMessageAction";
import { CopyReplyAction } from "./CopyReplyAction";
import { EditComposerBranchOrRevert } from "./EditComposerSend";
import { RateMessageActions } from "./RateMessageActions";
import { TurnAppendix } from "../thread/TurnAppendix";
import { RegenerateAction } from "./RegenerateAction";
import { motion } from "motion/react";
import { toast } from "sonner";
import { z } from "zod";

import { isInputRejected, toUserMessage } from "@/lib/api/errors";
import { isWithdrawnText } from "@/lib/conversations/withdrawnText";
import { modelMarkdownComponents } from "@/lib/markdown/modelImage";
import { useEntrance } from "@/lib/motion";

import {
  Message,
  MessageAction,
  MessageActions,
  MessageContent,
} from "@/components/ai-elements/message";
import {
  Reasoning,
  ReasoningContent,
  ReasoningTrigger,
} from "@/components/ai-elements/reasoning";
import { Button } from "@/components/ui/button";

import { AssistantThinkingPlaceholder } from "./AssistantThinkingPlaceholder";
import { FailureNotice } from "./FailureNotice";
import { ExploreMark } from "./ExploreMark";
import { SupersededBadge } from "./SupersededBadge";
import { ConsultRecord } from "./parts/ConsultRecap";
import { FollowUpsUnderReply } from "./parts/DataFollowUps";
import { ProposalCard } from "./parts/ProposalCard";
import { SeparationCard } from "./parts/SeparationCard";
import { UserAttachments } from "./parts/UserAttachments";
import { StoppedNotice } from "./StoppedNotice";
import { VouchedLink, VouchedLinks, vouchedLinksOf } from "./vouchedLinks";
import { dataPartRenderers } from "./dataPartRegistry";
import { useReadOnlyThread } from "../readOnlyThread";
import { messageAnchorId } from "../thread/messageAnchor";
import { TraceAnchor, type TraceAnchorProps } from "../thread/TraceAnchor";

const markdownRemarkPlugins = [remarkGfm];

const replyMarkdownComponents = { ...modelMarkdownComponents, a: VouchedLink };

const Text: TextMessagePartComponent = ({ providerMetadata }) =>
  isWithdrawnText(providerMetadata) ? null : <ReplyText />;

function ReplyText() {
  const content = useAuiState((s) => s.message.content);
  return (
    <VouchedLinks value={vouchedLinksOf(content)}>
      <MarkdownTextPrimitive
        remarkPlugins={markdownRemarkPlugins}
        components={replyMarkdownComponents}
        className="prose prose-sm max-w-none break-words [&>*:first-child]:mt-0 [&>*:last-child]:mb-0"
      />
    </VouchedLinks>
  );
}

const UserText: TextMessagePartComponent = ({ text }) => (
  <p className="whitespace-pre-wrap break-words">{text}</p>
);

export const ReasoningPart: ReasoningMessagePartComponent = ({ text, status }) => {
  const streaming = status.type === "running";
  if (!streaming && text.trim() === "") return null;
  return (
    <Reasoning isStreaming={streaming}>
      <ReasoningTrigger />
      <ReasoningContent>{text}</ReasoningContent>
    </Reasoning>
  );
};

const reportedUnknownDataKinds = new Set<string>();

const UnknownDataPartError: DataMessagePartComponent<unknown> = ({ name }) => {
  if (!reportedUnknownDataKinds.has(name)) {
    reportedUnknownDataKinds.add(name);
    toast.error(`Unknown data part: data-${name}`, {
      description:
        "No renderer registered for this kind. Add one in content/coreDataParts.ts " +
        "or content/strategyDataParts.ts, or stop emitting it from the backend.",
    });
  }
  return null;
};

// An answered card renders its record where its tool part sits; an open card
// docks on the composer. TraceAnchor draws the run's trace at its first anchor.
function ConsultUserToolPart(props: TraceAnchorProps) {
  return (
    <>
      <TraceAnchor {...props} />
      <ConsultRecord toolCallId={props.toolCallId} />
    </>
  );
}

// The proposal card renders where its tool part sits, the same way.
function ProposeChangesToolPart(props: TraceAnchorProps) {
  return (
    <>
      <TraceAnchor {...props} />
      <ProposalCard toolCallId={props.toolCallId} />
    </>
  );
}

// The separation card renders where its adoption call sits, the same way.
function AdoptSeparationToolPart(props: TraceAnchorProps) {
  return (
    <>
      <TraceAnchor {...props} />
      <SeparationCard toolCallId={props.toolCallId} />
    </>
  );
}

const contentComponents = {
  Text,
  Reasoning: ReasoningPart,
  tools: {
    by_name: {
      think: TraceAnchor,
      consult_user: ConsultUserToolPart,
      propose_changes: ProposeChangesToolPart,
      adopt_separating_strategy: AdoptSeparationToolPart,
    },
    Fallback: TraceAnchor,
  },
  data: { by_name: dataPartRenderers, Fallback: UnknownDataPartError },
} as const;

const userContentComponents = { ...contentComponents, Text: UserText } as const;

const MESSAGE_ENTRANCE = {
  initial: { opacity: 0, y: 6 },
  transition: { duration: 0.2, ease: "easeOut" as const },
};
const MESSAGE_SETTLED = { opacity: 1, y: 0 };

export function UserMessage() {
  const readOnly = useReadOnlyThread();
  const entrance = useEntrance(MESSAGE_ENTRANCE);
  return (
    <motion.div {...entrance} animate={MESSAGE_SETTLED}>
      <Message from="user">
        <UserAttachments />
        <MessageContent>
          <MessagePrimitive.Content components={userContentComponents} />
        </MessageContent>
        <ActionBarPrimitive.Root asChild hideWhenRunning>
          <MessageActions className="justify-end opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100">
            <ActionBarPrimitive.Copy asChild>
              <MessageAction tooltip="Copy">
                <Copy />
              </MessageAction>
            </ActionBarPrimitive.Copy>
            {readOnly ? null : (
              <ActionBarPrimitive.Edit asChild>
                <MessageAction tooltip="Edit">
                  <Pencil />
                </MessageAction>
              </ActionBarPrimitive.Edit>
            )}
          </MessageActions>
        </ActionBarPrimitive.Root>
      </Message>
    </motion.div>
  );
}

export function UserEditComposer() {
  const isLast = useAuiState((s) => s.message.isLast);
  const entrance = useEntrance(MESSAGE_ENTRANCE);
  return (
    <motion.div {...entrance} animate={MESSAGE_SETTLED}>
      <Message from="user">
        <ComposerPrimitive.Root
          data-testid="user-edit-composer"
          className="ml-auto flex w-full max-w-2xl flex-col gap-2 rounded-lg border bg-card px-3 py-2"
        >
          <ComposerPrimitive.Input
            autoFocus
            className="w-full resize-none bg-transparent text-sm outline-none"
          />
          <div className="flex justify-end gap-2">
            <ComposerPrimitive.Cancel asChild>
              <Button type="button" variant="ghost" size="sm">
                <X className="mr-1 h-3.5 w-3.5" /> Cancel
              </Button>
            </ComposerPrimitive.Cancel>
            {isLast ? (
              <ComposerPrimitive.Send asChild>
                <Button type="button" size="sm">
                  <Check className="mr-1 h-3.5 w-3.5" /> Save
                </Button>
              </ComposerPrimitive.Send>
            ) : (
              <EditComposerBranchOrRevert />
            )}
          </div>
        </ComposerPrimitive.Root>
      </Message>
    </motion.div>
  );
}

const ASSISTANT_ERROR_DEFAULT = "The model couldn't finish this turn.";

type FailureCarrier = {
  status?: { type: string; reason?: string; error?: unknown };
  content: readonly { type: string; name?: string }[];
};

const FAILURE_PART_NAMES: ReadonlySet<string> = new Set([
  "turn-failed",
  "turn-withdrawn",
]);

function isFailedPart(part: { type: string; name?: string }): boolean {
  const name = part.type === "data" ? part.name : part.type.replace(/^data-/, "");
  return name !== undefined && FAILURE_PART_NAMES.has(name);
}

const rawErrorSchema = z.union([
  z.string().min(1),
  z.object({ message: z.string().min(1) }).transform((value) => value.message),
]);

/** The live error, or null when the turn already carries its durable
 * `data-turn-failed` or `data-turn-withdrawn` part, which says the same thing
 * and survives a reload. */
export function selectAssistantErrorDetail(m: FailureCarrier): string | null {
  if (m.status?.type !== "incomplete") return null;
  if (m.status.reason === "cancelled") return null;
  if (m.content.some(isFailedPart)) return null;
  const raw = rawErrorSchema.safeParse(m.status.error);
  if (!raw.success) return ASSISTANT_ERROR_DEFAULT;
  return toUserMessage(new Error(raw.data), ASSISTANT_ERROR_DEFAULT);
}

export function selectInputRejected(m: Pick<FailureCarrier, "status">): boolean {
  if (m.status?.type !== "incomplete") return false;
  const raw = rawErrorSchema.safeParse(m.status.error);
  return raw.success && isInputRejected(new Error(raw.data));
}

function AssistantErrorCard() {
  const aui = useAui();
  const detail = useAuiState((s) => selectAssistantErrorDetail(s.message));
  const rejected = useAuiState((s) => selectInputRejected(s.message));
  const index = useAuiState((s) => s.message.index);
  if (typeof detail !== "string") return null;
  if (!rejected) return <FailureNotice detail={detail} />;
  return (
    <FailureNotice
      detail={detail}
      retry={false}
      onEdit={() =>
        aui
          .thread()
          .message({ index: index - 1 })
          .composer()
          .beginEdit()
      }
    />
  );
}

function selectAssistantStopped(m: ThreadMessage): boolean {
  return m.status?.type === "incomplete" && m.status.reason === "cancelled";
}

function AssistantStoppedNotice() {
  const stopped = useAuiState((s) => selectAssistantStopped(s.message));
  if (stopped !== true) return null;
  return <StoppedNotice />;
}

export function AssistantMessage() {
  const messageId = useAuiState((s) => s.message.id);
  const readOnly = useReadOnlyThread();
  const entrance = useEntrance(MESSAGE_ENTRANCE);
  return (
    <motion.div {...entrance} animate={MESSAGE_SETTLED}>
      <Message from="assistant" id={messageAnchorId(messageId)}>
        <MessageContent>
          <ExploreMark />
          <SupersededBadge />
          <MessagePrimitive.Content components={contentComponents} />
          <AssistantThinkingPlaceholder />
          <FollowUpsUnderReply />
          <TurnAppendix />
          <AssistantErrorCard />
          <AssistantStoppedNotice />
        </MessageContent>
        <ActionBarPrimitive.Root asChild hideWhenRunning>
          <MessageActions className="opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100">
            <CopyReplyAction />
            {readOnly ? null : (
              <>
                <ActionBarPrimitive.Reload asChild>
                  <RegenerateAction />
                </ActionBarPrimitive.Reload>
                <BranchMessageAction />
                <RateMessageActions />
              </>
            )}
          </MessageActions>
        </ActionBarPrimitive.Root>
      </Message>
    </motion.div>
  );
}
