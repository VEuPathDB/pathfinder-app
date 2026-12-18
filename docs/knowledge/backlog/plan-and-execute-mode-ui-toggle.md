---
type: backlog
status: open
---

# Plan and execute mode UI toggle

The Plan and execute mode toggle was removed from the frontend Settings modal (`ExecutionSettings.tsx`, `ModelSettings.tsx`, `useSettingsStore.ts`, `Composer.tsx`, `ComposerAttachments.tsx`, and `turnPicks.ts`) to keep alpha testing focused on the default single-agent flow.

## Current state

- The backend `ChatRequestBody.plan_execute` and `plan_execute_provider` fields, LangGraph checkpoint support, and tier pair endpoints remain intact.
- Existing threads and checkpoints created with Plan and execute mode continue to deserialize without breaking changes.

## Follow-up

If alpha testing shows clear demand for an explicit planner/executor mode:

1. Reintroduce the toggle and provider pair picker in `ExecutionSettings.tsx` backed by `useSettingsStore.ts`.
2. Re-wire `planExecute` and `planExecuteProvider` through `turnPicks.ts`, `buildRequestBody.ts`, and `useChatRuntime.ts`.
3. Evaluate planner/executor quality and latency against the default single-agent flow before enabling by default.
