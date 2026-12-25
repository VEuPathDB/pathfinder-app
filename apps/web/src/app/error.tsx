"use client";

import { ApiErrorScreen } from "@/app/components/ApiErrorScreen";

export default function RootError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <ApiErrorScreen
      title="Something went wrong"
      error={error.message || "An unexpected error occurred."}
      onRetry={reset}
    />
  );
}
