import { redirect } from "next/navigation";

import { studyTabUrl } from "@/lib/routes";

export default async function LegacyEdaRoute({
  params,
}: {
  params: Promise<{ conversationId: string }>;
}) {
  const { conversationId } = await params;
  redirect(studyTabUrl(conversationId));
}
