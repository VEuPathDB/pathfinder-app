"use client";

import { useAuiState } from "@assistant-ui/react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { forkStrategy } from "@strategist/shared/generated/hooks/useForkStrategy";
import { listScratchpadNotesQueryOptions } from "@strategist/shared/generated/hooks/useListScratchpadNotes";
import { revertToMessage } from "@strategist/shared/generated/hooks/useRevertToMessage";
import { conversationSnapshotOptions } from "@/features/conversation/api/conversationSnapshot";
import { recordProductEvent } from "@/lib/api/productEvents";
import { listStrategiesQueryOptions } from "@strategist/shared/generated/hooks/useListStrategies";
import { refetchStrategy } from "@/lib/api/strategy";
import { toUserMessage } from "@/lib/api/errors";
import { chatUrl, conversationIdFromPath } from "@/lib/routes";
import { useSessionStore } from "@/state/useSessionStore";

import { BranchOrRevertDialog, type EditAction } from "./BranchOrRevertDialog";

function dialogError(branchError: unknown, revertError: unknown): string | null {
  if (branchError != null) return toUserMessage(branchError, "Could not branch");
  if (revertError != null) return toUserMessage(revertError, "Could not revert");
  return null;
}

export function EditComposerBranchOrRevert() {
  const messageId = useAuiState((s) => s.message.id);
  const parentId = useAuiState((s) => s.message.parentId);
  const composerText = useAuiState((s) => s.message.composer.text);
  const pathname = usePathname();
  const router = useRouter();
  const queryClient = useQueryClient();
  const setPendingSubmission = useSessionStore((s) => s.setPendingUserSubmission);
  const bumpChatResetCounter = useSessionStore((s) => s.bumpChatResetCounter);

  const [dialogOpen, setDialogOpen] = useState(false);

  const conversationId = conversationIdFromPath(pathname);

  const branchMutation = useMutation({
    mutationFn: async (content: string) => {
      if (conversationId === null || parentId === null) {
        throw new Error("Cannot branch from here");
      }
      const fork = await forkStrategy(conversationId, { fromMessageId: parentId });
      return { fork, content };
    },
    onSuccess: ({ fork, content }) => {
      const siteId = useSessionStore.getState().selectedSite;
      void queryClient.invalidateQueries({
        queryKey: listStrategiesQueryOptions({ siteId }).queryKey,
      });
      setPendingSubmission({
        conversationId: fork.id,
        content,
      });
      setDialogOpen(false);
      router.push(chatUrl(fork.id));
    },
  });

  const revertMutation = useMutation({
    mutationFn: async (content: string) => {
      if (conversationId === null) throw new Error("No conversation");
      await revertToMessage(conversationId, { messageId });
      recordProductEvent({ event: "turn_undone", messageId, conversationId });
      return content;
    },
    onSuccess: async (content) => {
      if (conversationId === null) return;
      const siteId = useSessionStore.getState().selectedSite;
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: conversationSnapshotOptions(conversationId).queryKey,
        }),
        refetchStrategy(queryClient, conversationId),
        queryClient.invalidateQueries({
          queryKey: listScratchpadNotesQueryOptions(conversationId).queryKey,
        }),
        queryClient.invalidateQueries({
          queryKey: listStrategiesQueryOptions({ siteId }).queryKey,
        }),
      ]);
      setPendingSubmission({
        conversationId,
        content,
      });
      bumpChatResetCounter();
      setDialogOpen(false);
    },
  });

  const busy: EditAction | null = branchMutation.isPending
    ? "branch"
    : revertMutation.isPending
      ? "revert"
      : null;
  const pending = busy !== null;

  const handleClick = () => {
    if (composerText.trim() === "") return;
    branchMutation.reset();
    revertMutation.reset();
    setDialogOpen(true);
  };

  return (
    <>
      <Button
        type="button"
        size="sm"
        onClick={handleClick}
        disabled={pending || composerText.trim() === ""}
        data-testid="edit-composer-branch-or-revert"
      >
        Save...
      </Button>
      <BranchOrRevertDialog
        open={dialogOpen}
        canBranch={parentId !== null}
        busy={busy}
        error={dialogError(branchMutation.error, revertMutation.error)}
        onBranch={() => branchMutation.mutate(composerText.trim())}
        onRevert={() => revertMutation.mutate(composerText.trim())}
        onCancel={() => {
          if (!pending) setDialogOpen(false);
        }}
      />
    </>
  );
}
