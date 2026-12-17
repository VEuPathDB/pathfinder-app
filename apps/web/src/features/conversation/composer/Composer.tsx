"use client";

import { ComposerPrimitive, useAuiState } from "@assistant-ui/react";
import { listModelsQueryOptions } from "@strategist/shared/generated/hooks/useListModels";
import { QueryClientContext, useQuery } from "@tanstack/react-query";
import { ArrowUp, Square } from "lucide-react";
import { use, useRef } from "react";

import { Button } from "@/components/ui/button";
import { ParamStepper } from "@/features/conversation/slash/ParamStepper";
import { SlashPopover } from "@/features/conversation/slash/SlashPopover";
import { commands } from "@/features/conversation/slash/registry";
import { useSlashCommands } from "@/features/conversation/slash/useSlashCommands";
import { THREAD_COLUMN } from "@/components/ai-elements/rhythm";
import { isPickableRole, promptRole } from "@/lib/models/phaseRoles";
import { PROVIDER_TABS } from "@/lib/models/providerMeta";
import { cn } from "@/lib/utils/cn";
import { stopTurn } from "@/lib/api/conversations";
import {
  useConversationDetail,
  useConversationExists,
} from "@/state/useConversationExists";
import { useSessionStore } from "@/state/useSessionStore";
import { useSettingsModalStore } from "@/state/useSettingsModalStore";
import { useSettingsStore } from "@/state/useSettingsStore";

import {
  AttachButton,
  ComposerAttachmentList,
  useAttachmentRefusal,
} from "./ComposerAttachments";
import { DockedCardView } from "./DockedCardView";
import { FocusedStepChip } from "./FocusedStepChip";
import { PaymentBanners, useComposerBlock } from "./QuotaExhaustedBanner";
import { useDockedCard } from "./useDockedCard";
import { SIGN_IN_TO_BUILD, useVeupathdbSignedIn } from "./useVeupathdbSignedIn";
import { SpendRing } from "./SpendRing";

const SEND_TO_STOP_GUARD_MS = 500;

/** True when a Stop click is the tail of a double-click on Send. */
export function stopClickBlocked(lastSendAt: number, now: number): boolean {
  return lastSendAt > 0 && now - lastSendAt < SEND_TO_STOP_GUARD_MS;
}

const DEFAULT_PLACEHOLDER = "Ask about strategies, genes, or data... (try /help)";
const ANSWER_PLACEHOLDER = "Or type your own answer";

const AI_NOTICE =
  "Strategist is an AI assistant and can make mistakes. Double-check important results.";

function ComposerModelPill({ assistantId }: { assistantId: string }) {
  const queryClient = use(QueryClientContext);
  if (queryClient === undefined) return null;
  return <ComposerModelPillLoaded assistantId={assistantId} />;
}

function ComposerModelPillLoaded({ assistantId }: { assistantId: string }) {
  const role = promptRole(assistantId);
  const pickedModelId = useSettingsStore((s) =>
    isPickableRole(role) ? (s.phaseModels[role] ?? null) : null,
  );
  const planExecuteEnabled = useSettingsStore((s) => s.planExecuteEnabled);
  const planExecuteProvider = useSettingsStore((s) => s.planExecuteProvider);
  const openSettings = useSettingsModalStore((s) => s.open);
  const { data } = useQuery(listModelsQueryOptions());
  const phaseDefaults = data?.phaseDefaults ?? {};
  const activeId =
    pickedModelId ?? phaseDefaults[role] ?? phaseDefaults["explore"] ?? null;
  if (activeId === null || activeId === "") return null;
  const entry = data?.models.find((m) => m.id === activeId);
  const activeProvider =
    planExecuteProvider ?? entry?.provider ?? data?.defaultProvider;
  const providerLabel =
    PROVIDER_TABS.find((tab) => tab.key === activeProvider)?.label ?? activeProvider;
  const label = planExecuteEnabled
    ? `Plan & execute - ${providerLabel ?? "Default"}`
    : (entry?.name ?? activeId.split(":").at(-1) ?? activeId);
  return (
    <Button
      type="button"
      variant="ghost"
      size="xs"
      onClick={() => openSettings("model")}
      className="h-7 rounded-md px-2 text-xs font-normal text-muted-foreground hover:text-foreground"
      title="Change model"
    >
      <span className="max-w-44 truncate">{label}</span>
    </Button>
  );
}

function ComposerFooter() {
  return (
    <div
      data-testid="composer-footer"
      className="flex flex-wrap items-center px-1 pt-1"
    >
      <p
        data-testid="ai-notice"
        className="min-w-64 flex-1 text-center text-[0.6875rem] text-muted-foreground"
      >
        {AI_NOTICE}
      </p>
    </div>
  );
}

export function Composer({
  conversationId,
  assistantId,
}: {
  conversationId: string;
  assistantId: string;
}) {
  const siteId = useSessionStore((s) => s.selectedSite);
  const payment = useComposerBlock(conversationId);
  const signedIn = useVeupathdbSignedIn();
  const blocked = payment.blocked || !signedIn;
  const attachmentRefusal = useAttachmentRefusal();
  const isRunning = useAuiState((s) => s.thread.isRunning);
  const docked = useDockedCard();
  const lastSendAt = useRef(0);
  const requestServerCancel = (): void => {
    stopTurn(conversationId);
  };
  const handleStopClick = (event: React.MouseEvent<HTMLButtonElement>): void => {
    if (stopClickBlocked(lastSendAt.current, Date.now())) {
      event.preventDefault();
      return;
    }
    requestServerCancel();
  };
  const { data: conversationDetail } = useConversationDetail(conversationId);
  const conversationExists = useConversationExists(conversationId);
  const slash = useSlashCommands({
    conversationId,
    siteId,
    stepCount: conversationDetail?.steps.length ?? 0,
    conversationExists,
  });

  return (
    <ComposerPrimitive.Root
      data-testid="message-composer"
      onSubmit={(event) => {
        if (docked.answerTyped()) event.preventDefault();
      }}
      className={cn(THREAD_COLUMN, "relative flex flex-col gap-1 bg-card pb-2 pt-2")}
    >
      <SlashPopover
        open={slash.menuOpen}
        query={slash.query}
        commands={commands}
        ctx={slash.ctx}
        activeIdx={slash.activeIdx}
        onSelect={slash.select}
        onHover={slash.setActiveIdx}
      />
      <ParamStepper
        open={slash.pendingCommand !== null}
        command={slash.pendingCommand}
        onComplete={(values) => {
          if (slash.pendingCommand !== null) {
            void slash.run(slash.pendingCommand, values);
          }
        }}
        onCancel={slash.cancel}
      />
      <PaymentBanners conversationId={conversationId} />
      <DockedCardView docked={docked} />
      <FocusedStepChip
        conversationId={conversationId}
        steps={conversationDetail?.steps ?? []}
      />
      <div
        className="flex flex-col gap-1.5 rounded-xl border border-border bg-background shadow-xs transition-[border-color,box-shadow] focus-within:border-ring/50 focus-within:ring-2 focus-within:ring-ring/15 aria-disabled:opacity-60"
        aria-disabled={blocked}
      >
        <ComposerPrimitive.Input
          data-testid="message-input"
          data-composer-input
          placeholder={
            !signedIn
              ? SIGN_IN_TO_BUILD
              : (payment.placeholder ??
                (docked.card === null ? DEFAULT_PLACEHOLDER : ANSWER_PLACEHOLDER))
          }
          className="max-h-36 w-full resize-none overflow-y-auto bg-transparent px-3.5 pt-3 pb-1 text-sm outline-none disabled:cursor-not-allowed"
          autoFocus
          disabled={blocked}
          onKeyDown={(event) => {
            if (
              attachmentRefusal !== null &&
              event.key === "Enter" &&
              !event.shiftKey
            ) {
              event.preventDefault();
              return;
            }
            slash.onKeyDown(event);
          }}
        />
        {slash.refusal !== null && (
          <p role="alert" className="px-3.5 text-xs text-destructive">
            {slash.refusal}
          </p>
        )}
        <ComposerAttachmentList assistantId={assistantId} refusal={attachmentRefusal} />
        <div
          data-testid="composer-controls"
          className="flex flex-wrap items-center justify-between gap-2 px-2 pb-2 pt-1"
        >
          <div className="flex items-center gap-1">
            <AttachButton assistantId={assistantId} />
            <ComposerModelPill assistantId={assistantId} />
            <SpendRing />
          </div>
          <div className="flex items-center justify-end gap-2">
            {isRunning ? (
              <ComposerPrimitive.Cancel asChild>
                <Button
                  type="button"
                  variant="destructive"
                  size="icon-sm"
                  data-testid="stop-button"
                  aria-label="Stop"
                  onClick={handleStopClick}
                  className="rounded-lg max-[900px]:min-h-11 max-[900px]:min-w-11"
                >
                  <Square className="size-3.5 fill-current" />
                </Button>
              </ComposerPrimitive.Cancel>
            ) : (
              <ComposerPrimitive.Send asChild>
                <Button
                  type="submit"
                  size="icon-sm"
                  data-testid="send-button"
                  aria-label="Send"
                  {...((blocked || attachmentRefusal !== null) && { disabled: true })}
                  onClick={(event) => {
                    if (slash.refuseUnknown() || docked.answerTyped()) {
                      event.preventDefault();
                      return;
                    }
                    lastSendAt.current = Date.now();
                  }}
                  className="rounded-lg max-[900px]:min-h-11 max-[900px]:min-w-11"
                >
                  <ArrowUp className="size-4" />
                </Button>
              </ComposerPrimitive.Send>
            )}
          </div>
        </div>
      </div>
      <ComposerFooter />
    </ComposerPrimitive.Root>
  );
}
