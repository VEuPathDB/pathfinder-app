"use client";

import type { FileMessagePartComponent } from "@assistant-ui/react";
import { Download } from "lucide-react";

import { useOwnerFilesShown } from "../../readOnlyThread";

const FORMAT_NAMES: Readonly<Record<string, string>> = {
  "text/csv": "CSV",
  "text/tab-separated-values": "TSV",
};

export const FileDownload: FileMessagePartComponent = ({
  data,
  mimeType,
  filename,
}) => {
  const shown = useOwnerFilesShown();
  const name = FORMAT_NAMES[mimeType] ?? filename ?? "result";
  if (!shown) return null;
  return (
    <a
      href={data}
      download={filename ?? ""}
      className="inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs font-medium text-primary hover:bg-muted"
    >
      <Download className="size-3.5" aria-hidden />
      {`Download the ${name} file`}
    </a>
  );
};
