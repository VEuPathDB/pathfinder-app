"use client";

import type { ReactElement } from "react";

import { yourDataUrl } from "@/lib/routes";
import { useSettingsStore } from "@/state/useSettingsStore";

import { SettingsSection, SettingsSwitch } from "./SettingsRow";

export function ExecutionSettings(): ReactElement {
  const codeExecutionEnabled = useSettingsStore((s) => s.codeExecutionEnabled);
  const setCodeExecutionEnabled = useSettingsStore((s) => s.setCodeExecutionEnabled);

  return (
    <SettingsSection title="Execution">
      <SettingsSwitch
        testId="code-execution-toggle"
        label="Python analysis"
        hint={
          <>
            Run Python code in an isolated sandbox on the selected AI provider&apos;s
            servers for calculations, ranking, and figures.{" "}
            <a
              href={yourDataUrl("sent")}
              target="_blank"
              rel="noreferrer"
              className="text-primary underline underline-offset-2 hover:text-primary/80"
            >
              Learn more about your data
            </a>
            .
          </>
        }
        checked={codeExecutionEnabled}
        onCheckedChange={setCodeExecutionEnabled}
      />
    </SettingsSection>
  );
}
