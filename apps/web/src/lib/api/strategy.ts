"use client";

import { queryOptions, type QueryClient, type QueryKey } from "@tanstack/react-query";
import type { ConversationResponse, Strategy } from "@strategist/shared";
import { getStrategy } from "@strategist/shared/generated/hooks/useGetStrategy";

import { APIError } from "./http";

export function toStrategy(response: ConversationResponse): Strategy {
  return {
    ...response,
    steps: response.steps ?? [],
    rootStepId: response.rootStepId ?? null,
    recordType: response.recordType ?? null,
    isSaved: response.isSaved ?? false,
  };
}

export function strategyQueryKey(conversationId: string) {
  return ["conversations", conversationId, "detail"] as const;
}

export function isStrategyQueryKey(queryKey: QueryKey): boolean {
  return (
    queryKey.length === 3 && queryKey[0] === "conversations" && queryKey[2] === "detail"
  );
}

/**
 * Store a strategy the server answered. A read still in flight began before this
 * answer, so it is cancelled.
 */
export function writeStrategy(
  client: QueryClient,
  conversationId: string,
  strategy: Strategy,
): void {
  void client.cancelQueries({ queryKey: strategyQueryKey(conversationId) });
  client.setQueryData<Strategy>(strategyQueryKey(conversationId), strategy);
}

export async function refetchStrategy(
  client: QueryClient,
  conversationId: string,
): Promise<void> {
  await client.invalidateQueries({ queryKey: strategyQueryKey(conversationId) });
}

/** The caller's conversation, or null when there is none: a conversation that
 *  belongs to another user is refused with 403 and is none of the caller's. */
async function fetchStrategy(conversationId: string): Promise<Strategy | null> {
  try {
    const raw = await getStrategy(conversationId);
    return toStrategy(raw);
  } catch (err) {
    if (err instanceof APIError && (err.status === 404 || err.status === 403)) {
      return null;
    }
    throw err;
  }
}

export function strategyQueryOptions(conversationId: string) {
  return queryOptions({
    queryKey: strategyQueryKey(conversationId),
    queryFn: () => fetchStrategy(conversationId),
    staleTime: Infinity,
    gcTime: Infinity,
  });
}
