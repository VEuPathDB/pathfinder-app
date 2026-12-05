export function triggerDownload(url: string, filename?: string): void {
  const a = document.createElement("a");
  a.href = url;
  a.download = filename ?? "";
  document.body.appendChild(a);
  a.click();
  a.remove();
}
