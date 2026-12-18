import { DATA_STATEMENT_VERSION } from "@strategist/shared";

export const YOUR_DATA_LAST_UPDATED = new Date(
  `${DATA_STATEMENT_VERSION}T00:00:00Z`,
).toLocaleDateString("en-US", {
  timeZone: "UTC",
  year: "numeric",
  month: "long",
  day: "numeric",
});

export const YOUR_DATA_IN_BRIEF: readonly string[] = [
  "Your messages, the files you attach, and VEuPathDB data read for your answer go to the chosen AI provider (OpenAI by default). Python analysis runs in that provider's sandbox (10 MiB per file, temp files deleted post-turn). Injection checks, search matching, titles, and memory search always use OpenAI.",
  "Results and counts come from VEuPathDB's own searches. Each strategy Strategist builds is a normal VEuPathDB strategy in your account, which you can open on the site and check.",
  "The AI can be wrong. It can choose the wrong search or misread your question.",
  "Strategist keeps your conversations, gene sets and memories until you delete them. You can delete them in the conversation list and in Settings. The team may read a conversation to find and fix a problem, whatever you choose for learning.",
  "Learning from your strategies is your choice. If it is on, Strategist may use copies of your conversations and strategies to improve Strategist for everyone: people on the team read them, and parts can become test cases or shared examples the assistant draws on when helping other researchers. Shared copies never carry your name or account. You can change this at any time in Settings, on the Privacy tab.",
  "You can use your own OpenAI, Anthropic or Google key. Strategist stores it sealed and sends it only to its provider.",
  "Questions or concerns: write to help@veupathdb.org.",
];
