export function insertSavedMessage(savedName: string, stepName: string | null): string {
  return stepName === null
    ? `Start the strategy from my saved strategy "${savedName}".`
    : `Combine my saved strategy "${savedName}" with the step "${stepName}".`;
}
