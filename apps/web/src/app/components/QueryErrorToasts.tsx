"use client";

import { toast } from "sonner";
import { useIsomorphicLayoutEffect } from "usehooks-ts";

import { setQueryErrorHandler } from "@/lib/query/client";
import { handleWdkAuthRefusal } from "@/state/useAuthGateStore";

/**
 * Sends a failed query to a toast, or to the sign-in request when the refusal
 * is about the VEuPathDB account. Every app shell mounts this, including on a
 * site Strategist cannot reach, where the sign-in prompt itself does not render.
 */
export function QueryErrorToasts(): null {
  useIsomorphicLayoutEffect(() => {
    setQueryErrorHandler((notice) => {
      if (handleWdkAuthRefusal(notice.error)) return;
      toast.error(notice.message);
    });
    return () => setQueryErrorHandler(null);
  }, []);
  return null;
}
