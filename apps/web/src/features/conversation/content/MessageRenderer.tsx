"use client";

import {
  ActionBarPrimitive,
  ComposerPrimitive,
  MessagePrimitive,
  useAuiState,
  type DataMessagePartComponent,
  type TextMessagePartComponent,
} from "@assistant-ui/react";
import { MarkdownTextPrimitive } from "@assistant-ui/react-markdown";
import remarkGfm from "remark-gfm";
import { Check, ChevronDown, Copy, Pencil, X } from "lucide-react";
import { useState } from "react";
import { useIsomorphicLayoutEffect } from "usehooks-ts";

import { BranchMessageAction } from "./BranchMessageAction";
import { CopyReplyAction } from "./CopyReplyAction";
import { EditComposerBranchOrRevert } from "./EditComposerSend";
import { RateMessageActions } from "./RateMessageActions";
import { TurnSummary } from "../thread/TurnSummary";
import { RegenerateAction } from "./RegenerateAction";
import { motion } from "motion/react";
import { toast } from "sonner";

import { isWithdrawnText } from "@/lib/conversations/withdrawnText";
import { modelMarkdownComponents } from "@/lib/markdown/modelImage";
import { remarkStripSandboxLinks } from "@/lib/markdown/stripSandboxLinks";
import { useEntrance } from "@/lib/motion";

import {
  Message,
  MessageAction,
  MessageActions,
  MessageContent,
} from "@/components/ai-elements/message";
import { Button } from "@/components/ui/button";

import { AssistantErrorCard, AssistantStoppedNotice } from "./assistantErrors";
import { AssistantThinkingPlaceholder } from "./AssistantThinkingPlaceholder";
import { LiveClockProvider } from "./liveClock";
import { ThinkingLine } from "./ThinkingLine";
import { ConsultRecord } from "./parts/ConsultRecap";
import { UnderReply } from "./UnderReply";
import { FileDownload } from "./parts/FileDownload";
import { SeparationCard } from "./parts/SeparationCard";
import { UserAttachments } from "./parts/UserAttachments";
import { UserFocusedSteps } from "./parts/UserFocusedSteps";
import {
  vouchedLinksKeyOf,
  VouchedLink,
  VouchedLinks,
  vouchedLinksOf,
} from "./vouchedLinks";
import { dataPartRenderers } from "./dataPartRegistry";
import { useReadOnlyThread } from "../readOnlyThread";
import { messageAnchorId } from "../thread/messageAnchor";
import { ToolApprovalControls } from "./parts/ToolApprovalControls";
import { summarizeTurnActivity, TurnActivityProvider } from "./turnActivityContext";
import { cn } from "@/lib/utils/cn";

const markdownRemarkPlugins = [remarkGfm, remarkStripSandboxLinks];

const replyMarkdownComponents = { ...modelMarkdownComponents, a: VouchedLink };

const Text: TextMessagePartComponent = ({ providerMetadata }) =>
  isWithdrawnText(providerMetadata) ? null : <ReplyText />;

function ReplyText() {
  const linksKey = useAuiState((s) => vouchedLinksKeyOf(s.message.content));
  const vouched = vouchedLinksOf(linksKey);
  return (
    <VouchedLinks value={vouched}>
      <MarkdownTextPrimitive
        smooth={{ minCommitMs: 16 }}
        remarkPlugins={markdownRemarkPlugins}
        components={replyMarkdownComponents}
        className="prose prose-sm sm:text-[0.9375rem] max-w-none leading-7 break-words [&>*:first-child]:mt-0 [&>*:last-child]:mb-0"
      />
    </VouchedLinks>
  );
}

const UserText: TextMessagePartComponent = ({ text }) => (
  <p className="whitespace-pre-wrap break-words">{text}</p>
);

const reportedUnknownDataKinds = new Set<string>();

const RETIRED_DATA_KINDS: ReadonlySet<string> = new Set([
  "data-strategy-link",
  "data-strategy-meta",
  "data-turn-route",
]);

const UnknownDataPartError: DataMessagePartComponent<unknown> = ({ name }) => {
  const retired = RETIRED_DATA_KINDS.has(`data-${name}`);
  useIsomorphicLayoutEffect(() => {
    if (retired || reportedUnknownDataKinds.has(name)) return;
    reportedUnknownDataKinds.add(name);
    toast.error(`Unknown data part: data-${name}`, {
      description:
        "No renderer registered for this kind. Add one in content/coreDataParts.ts " +
        "or content/strategyDataParts.ts, or stop emitting it from the backend.",
    });
  }, [name, retired]);
  return null;
};

interface ToolPartProps {
  toolCallId: string;
}

function ToolApprovalPart({ toolCallId }: ToolPartProps) {
  return <ToolApprovalControls toolCallId={toolCallId} />;
}

// Pending and answered consult cards render inline where the tool part sits.
function ConsultUserToolPart({ toolCallId }: ToolPartProps) {
  return (
    <>
      <ToolApprovalControls toolCallId={toolCallId} />
      <ConsultRecord toolCallId={toolCallId} />
    </>
  );
}

// Pending and decided separation cards render inline where the adoption call sits.
function AdoptSeparationToolPart({ toolCallId }: ToolPartProps) {
  return (
    <>
      <ToolApprovalControls toolCallId={toolCallId} />
      <SeparationCard toolCallId={toolCallId} />
    </>
  );
}

const contentComponents = {
  Text,
  Reasoning: ThinkingLine,
  tools: {
    by_name: {
      consult_user: ConsultUserToolPart,
      adopt_separating_strategy: AdoptSeparationToolPart,
    },
    Fallback: ToolApprovalPart,
  },
  data: { by_name: dataPartRenderers, Fallback: UnknownDataPartError },
} as const;

const userContentComponents = { ...contentComponents, Text: UserText } as const;

const assistantContentComponents = {
  ...contentComponents,
  File: FileDownload,
} as const;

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
        <UserFocusedSteps />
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

export function AssistantMessage() {
  const messageId = useAuiState((s) => s.message.id);
  const hasTrace = useAuiState(
    (s) => summarizeTurnActivity(s.message.content).hasTrace,
  );
  const hasReply = useAuiState(
    (s) => summarizeTurnActivity(s.message.content).hasReply,
  );
  const isRunning = useAuiState((s) => s.message.status?.type === "running");
  const readOnly = useReadOnlyThread();
  const entrance = useEntrance(MESSAGE_ENTRANCE);
  const [activityOpen, setActivityOpen] = useState(false);
  const collapsible = !isRunning && hasTrace && hasReply;

  return (
    <motion.div {...entrance} animate={MESSAGE_SETTLED}>
      <Message from="assistant" id={messageAnchorId(messageId)}>
        <MessageContent>
          {collapsible && (
            <button
              type="button"
              data-testid="activity-trace-toggle"
              aria-expanded={activityOpen}
              onClick={() => setActivityOpen(!activityOpen)}
              className="inline-flex h-8 w-fit items-center gap-2 rounded-md px-2 text-sm font-medium text-foreground/80 transition-colors hover:bg-muted/50 hover:text-foreground"
            >
              <ChevronDown
                aria-hidden
                strokeWidth={2.5}
                className={cn(
                  "size-4 shrink-0 text-foreground/75 transition-transform",
                  activityOpen && "rotate-180",
                )}
              />
              <span>
                {activityOpen
                  ? "Hide reasoning and actions"
                  : "Show reasoning and actions"}
              </span>
            </button>
          )}
          <TurnActivityProvider value={{ collapsed: collapsible && !activityOpen }}>
            <LiveClockProvider>
              <MessagePrimitive.Content components={assistantContentComponents} />
              <AssistantThinkingPlaceholder />
            </LiveClockProvider>
          </TurnActivityProvider>
          <UnderReply />
          <TurnSummary />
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
