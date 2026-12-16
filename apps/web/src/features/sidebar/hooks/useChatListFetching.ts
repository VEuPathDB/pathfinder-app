"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";

import type { ConversationResponse } from "@strategist/shared/generated/types/ConversationResponse";
import { listStrategiesQueryOptions } from "@strategist/shared/generated/hooks/useListStrategies";
import { listDismissedStrategiesQueryOptions } from "@strategist/shared/generated/hooks/useListDismissedStrategies";
import { authStatusOptions } from "@/lib/api/veupathdb-auth";

interface UseChatListFetchingArgs {
  siteId: string;
}

export interface ChatListFetchingResult {
  chats: ConversationResponse[];
  dismissedChats: ConversationResponse[];
  isLoading: boolean;
  isFetched: boolean;
  invalidate: () => Promise<void>;
}

export function useChatListFetching({
  siteId,
}: UseChatListFetchingArgs): ChatListFetchingResult {
  const { data: authStatus } = useQuery(authStatusOptions(siteId));
  const queryClient = useQueryClient();

  const queryEnabled = authStatus?.signedIn === true && siteId !== "";

  const listOpts = listStrategiesQueryOptions({ siteId });
  const dismissedOpts = listDismissedStrategiesQueryOptions({ siteId });

  const listQuery = useQuery({ ...listOpts, enabled: queryEnabled });
  const dismissedQuery = useQuery({ ...dismissedOpts, enabled: queryEnabled });

  const invalidate = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: listOpts.queryKey }),
      queryClient.invalidateQueries({ queryKey: dismissedOpts.queryKey }),
    ]);
  };

  return {
    chats: listQuery.data ?? [],
    dismissedChats: dismissedQuery.data ?? [],
    isLoading: listQuery.isLoading,
    isFetched: listQuery.isFetched,
    invalidate,
  };
}
