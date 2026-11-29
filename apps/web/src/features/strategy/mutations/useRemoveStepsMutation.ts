"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import type { ConversationResponse } from "@strategist/shared";
import { applyOperationEndpoint } from "@strategist/shared/generated/hooks/useApplyOperationEndpoint";

import { refetchStrategy, toStrategy, writeStrategy } from "@/lib/api/strategy";
import { toUserMessage } from "@/lib/api/errors";

interface UseRemoveStepsArgs {
  conversationId: string;
  siteId: string;
}

export function useRemoveStepsMutation({ conversationId, siteId }: UseRemoveStepsArgs) {
  const queryClient = useQueryClient();
  return useMutation<ConversationResponse | null, Error, string[]>({
    mutationFn: (stepIds) =>
      stepIds.reduce<Promise<ConversationResponse | null>>(
        (previous, stepId) =>
          previous.then(() =>
            applyOperationEndpoint(
              conversationId,
              { op: { kind: "deleteStep", stepId, resolution: "delete-subtree" } },
              { siteId },
            ),
          ),
        Promise.resolve(null),
      ),
    onSuccess: (response) => {
      if (response !== null) {
        writeStrategy(queryClient, conversationId, toStrategy(response));
      }
    },
    onError: (error) => {
      void refetchStrategy(queryClient, conversationId);
      toast.error(toUserMessage(error, "Could not remove the disconnected steps."));
    },
  });
}
