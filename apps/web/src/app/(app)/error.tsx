"use client";

import { AppShellError } from "@/app/components/AppShellError";

export default function AppSegmentError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return <AppShellError error={error} resetErrorBoundary={reset} />;
}
