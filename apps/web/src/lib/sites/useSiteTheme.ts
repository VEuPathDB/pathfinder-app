import { useIsomorphicLayoutEffect } from "usehooks-ts";
import { useChartThemeVersion } from "@/lib/components/charts/chartTheme";
import { applySiteTheme } from "@/lib/sites/siteTheme";

/**
 * Applies the selected site's brand color to the document root whenever the
 * site ID or theme attributes change.
 */
export function useSiteTheme(siteId: string): void {
  const themeVersion = useChartThemeVersion();
  useIsomorphicLayoutEffect(() => {
    if (siteId) applySiteTheme(siteId);
  }, [siteId, themeVersion]);
}
