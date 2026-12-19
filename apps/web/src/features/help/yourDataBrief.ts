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
  "When you send a message, it goes to the AI provider you selected along with any files you attach and the VEuPathDB search context needed for that reply. Python analyses run in the provider's isolated sandbox (up to 10 MiB per file), and temporary files are removed after the reply finishes.",
  "A few behind-the-scenes helpers (matching your question to site searches, safety checks, conversation titles, and memory search) always run on OpenAI.",
  "Every count, gene set, and strategy comes directly from VEuPathDB. Strategies you build are saved as normal strategies in your VEuPathDB account, where you can inspect and re-run them anytime.",
  "AI assistants can still make mistakes, such as choosing an overly broad search or misreading a cutoff. Always double-check important gene sets and strategy steps.",
  "Your conversations, gene sets, and memories stay private to your account until you delete them in the sidebar or Settings. The VEuPathDB team may inspect a conversation when diagnosing bugs or support requests.",
  "Optional learning is off unless you turn it on under Privacy. If enabled, de-identified copies of finished conversations may be used to improve search accuracy and test cases. Your name and account are never included.",
  "You can bring your own OpenAI, Anthropic, or Google API key in Settings. Keys are stored encrypted and sent only to their provider.",
];
