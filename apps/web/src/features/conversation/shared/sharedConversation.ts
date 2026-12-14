import { queryOptions } from "@tanstack/react-query";
import { reduceSnapshot } from "@veupathdb/assistant-client";
import type { UIMessage } from "ai";
import { z } from "zod";
import { getShared } from "@strategist/shared/generated/hooks/useGetShared";
import { getSharedContext } from "@strategist/shared/generated/hooks/useGetSharedContext";
import { getSharedSnapshot } from "@strategist/shared/generated/hooks/useGetSharedSnapshot";
import type { SharedContext } from "@strategist/shared/generated/types/SharedContext";
import type { SharedConversation } from "@strategist/shared/generated/types/SharedConversation";

import { APIError } from "@/lib/api/http";
import { toStrategy } from "@/lib/api/strategy";
import { analysisSnapshotOf } from "@/state/eda";

import type { RailSource } from "../rail/railSource";

export const SHARED_POLL_MS = 4000;
export const SHARED_LIVE_POLL_MS = 1500;

export type SharedRefusal = "gone" | "locked" | "failed";

const lockedSchema = z.object({ code: z.literal("SHARE_LOCKED") });

export function passwordHeader(
  password: string | null,
): { "X-Share-Password": string } | undefined {
  return password === null ? undefined : { "X-Share-Password": password };
}

export function sharedRefusalOf(error: unknown): SharedRefusal {
  if (!(error instanceof APIError)) return "failed";
  if (error.status === 404) return "gone";
  if (lockedSchema.safeParse(error.data).success) return "locked";
  return "failed";
}

const RETRIES = 2;
const RETRY_DELAY_MS = 1000;

export function sharedRetry(failures: number, error: unknown): boolean {
  return failures < RETRIES && sharedRefusalOf(error) === "failed";
}

export function sharedPollAfter(error: unknown): number | false {
  return error === null || sharedRefusalOf(error) === "failed" ? SHARED_POLL_MS : false;
}

export function sharedHeadOptions(token: string, password: string | null) {
  return queryOptions({
    queryKey: ["shared", token, password] as const,
    queryFn: () => getShared(token, passwordHeader(password)),
    refetchInterval: (query) =>
      query.state.error === null && query.state.data?.turnInFlight === true
        ? SHARED_LIVE_POLL_MS
        : sharedPollAfter(query.state.error),
    retry: sharedRetry,
    retryDelay: RETRY_DELAY_MS,
  });
}

export function sharedMessagesOptions(
  token: string,
  password: string | null,
  cursor: number,
  includeInFlight = false,
) {
  return queryOptions({
    queryKey: ["shared", token, password, "snapshot", cursor, includeInFlight] as const,
    queryFn: async (): Promise<{ cursor: number; messages: UIMessage[] }> => ({
      cursor,
      messages: reduceSnapshot(
        (
          await getSharedSnapshot(
            token,
            includeInFlight ? { includeInFlight: true } : undefined,
            passwordHeader(password),
          )
        ).chunks,
      ),
    }),
    staleTime: includeInFlight ? 0 : Infinity,
    refetchInterval: (query) =>
      includeInFlight
        ? SHARED_LIVE_POLL_MS
        : query.state.status === "error"
          ? SHARED_POLL_MS
          : false,
    retry: sharedRetry,
    retryDelay: RETRY_DELAY_MS,
  });
}

export function sharedContextOptions(
  token: string,
  password: string | null,
  cursor: number,
  revision: string,
) {
  return queryOptions({
    queryKey: ["shared", token, password, "context", cursor, revision] as const,
    queryFn: () => getSharedContext(token, passwordHeader(password)),
    staleTime: Infinity,
    refetchInterval: (query) =>
      query.state.status === "error" ? SHARED_POLL_MS : false,
    retry: sharedRetry,
    retryDelay: RETRY_DELAY_MS,
  });
}

export function sharedRailSource(
  token: string,
  head: SharedConversation,
  context: SharedContext,
): RailSource {
  return {
    key: `shared:${token}`,
    siteId: head.siteId,
    strategy: toStrategy(context.strategy),
    study: context.study === null ? null : analysisSnapshotOf(context.study),
    activeTasks: [],
    owner: null,
  };
}
