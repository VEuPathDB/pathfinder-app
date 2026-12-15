import { queryOptions } from "@tanstack/react-query";
import { getEdaVizArtifact } from "@strategist/shared/generated/hooks/useGetEdaVizArtifact";
import { getSharedEdaVizArtifact } from "@strategist/shared/generated/hooks/useGetSharedEdaVizArtifact";
import type { EdaVizArtifactPayload } from "@strategist/shared/generated/types/EdaVizArtifactPayload";

export interface VizArtifactShareAccess {
  token: string;
  password: string | null;
}

export function vizArtifactOptions(
  artifactId: string,
  shared: VizArtifactShareAccess | null,
) {
  return queryOptions<EdaVizArtifactPayload>({
    queryKey:
      shared === null
        ? ["eda", "viz-artifact", artifactId]
        : ["shared", shared.token, "eda", "viz-artifact", artifactId],
    queryFn: () =>
      shared === null
        ? getEdaVizArtifact(artifactId)
        : getSharedEdaVizArtifact(
            shared.token,
            artifactId,
            shared.password === null
              ? undefined
              : { "X-Share-Password": shared.password },
          ),
    staleTime: Infinity,
    gcTime: 30 * 60_000,
  });
}
