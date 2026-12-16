"use client";

import { Toaster } from "sonner";

import { useIsDarkTheme } from "@/lib/components/charts/chartTheme";

export function SonnerProvider() {
  const isDark = useIsDarkTheme();
  return (
    <Toaster
      position="top-right"
      theme={isDark ? "dark" : "light"}
      richColors
      closeButton
      expand
    />
  );
}
