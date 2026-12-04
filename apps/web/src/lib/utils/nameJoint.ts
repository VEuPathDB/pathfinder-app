const RELATION_END = /[<>=]$/;

export function nameJoint(name: string): string {
  const shown = name.trimEnd();
  return RELATION_END.test(shown) ? `${shown} ` : `${shown}: `;
}
