import { queryOptions } from "@tanstack/react-query";
import type { StepResultsQuery } from "@strategist/shared/generated/types/StepResultsQuery";
import type { StepResultsResponse } from "@strategist/shared/generated/types/StepResultsResponse";
import { getStepResultsQueryResponseSchema } from "@strategist/shared/generated/zod/getStepResultsSchema";

import { client } from "./client";

export function stepResultsOptions(conversationId: string, query: StepResultsQuery) {
  return queryOptions({
    queryKey: ["step-results", conversationId, query] as const,
    queryFn: async ({ signal }): Promise<StepResultsResponse> => {
      const res = await client<StepResultsResponse>({
        method: "GET",
        url: `/api/v1/conversations/${encodeURIComponent(conversationId)}/step-results`,
        params: {
          step: query.step ?? undefined,
          offset: query.offset,
          limit: query.limit,
          sortBy: query.sortBy ?? undefined,
          sortDir: query.sortDir,
        },
        signal,
      });
      return getStepResultsQueryResponseSchema.parse(res.data);
    },
  });
}
