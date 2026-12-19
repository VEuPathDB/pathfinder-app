import type { ReactNode } from "react";

import type { YourDataSection } from "@/lib/routes";

import { ExternalLink, InfoList, InfoPage, InfoSection } from "./InfoPage";
import { SettingsTabLink } from "./SettingsTabLink";
import { YOUR_DATA_IN_BRIEF, YOUR_DATA_LAST_UPDATED } from "./yourDataBrief";

function Section({
  id,
  title,
  children,
}: {
  id: YourDataSection;
  title: string;
  children: ReactNode;
}) {
  return (
    <InfoSection id={id} title={title}>
      {children}
    </InfoSection>
  );
}

export function YourDataPage() {
  return (
    <InfoPage
      title="Your data in Strategist"
      lead={
        <p className="mt-2 text-sm text-muted-foreground">
          Last updated: {YOUR_DATA_LAST_UPDATED}
        </p>
      }
    >
      <InfoSection id="in-brief" title="In brief">
        <InfoList>
          {YOUR_DATA_IN_BRIEF.map((point) => (
            <li key={point}>{point}</li>
          ))}
        </InfoList>
      </InfoSection>

      <Section id="sent" title="What goes to AI model providers">
        <p>
          To answer your question, Strategist shares your message, any file attached to
          that message, recent conversation context, your saved preferences, and the
          VEuPathDB information read for that step (search names, parameter settings,
          gene counts, IDs, and relevant record fields).
        </p>
        <p>
          This goes to the provider of the model you choose: OpenAI (default), Anthropic
          (Claude), or Google (Gemini). When Strategist runs Python for plots or custom
          statistics, the code executes in the provider&apos;s isolated sandbox rather
          than on VEuPathDB servers. Uploaded files are capped at 10 MiB per file (20
          MiB per message), and temporary files on the provider&apos;s side are deleted
          once the turn finishes.
        </p>
        <p>
          A few helper tasks always use OpenAI regardless of which conversation model
          you pick:
        </p>
        <InfoList>
          <li>screening messages and tool results for hidden prompt instructions;</li>
          <li>generating short conversation titles and summarizing long notes;</li>
          <li>
            matching your biological terms to the right VEuPathDB searches and parameter
            options;
          </li>
          <li>indexing and searching your saved memories.</li>
        </InfoList>
        <p>
          Each provider&apos;s policies govern how it handles API data:{" "}
          <ExternalLink href="https://openai.com/enterprise-privacy/">
            OpenAI enterprise privacy
          </ExternalLink>
          ,{" "}
          <ExternalLink href="https://www.anthropic.com/legal/commercial-terms">
            Anthropic commercial terms
          </ExternalLink>
          ,{" "}
          <ExternalLink href="https://www.anthropic.com/legal/privacy">
            Anthropic privacy policy
          </ExternalLink>
          , and{" "}
          <ExternalLink href="https://ai.google.dev/gemini-api/terms">
            Gemini API terms
          </ExternalLink>
          .
        </p>
      </Section>

      <Section id="other-services" title="Other services">
        <p>
          You sign in directly through VEuPathDB. Strategist never sees your password;
          it uses your active sign-in session solely to run searches, fetch counts, and
          save strategies inside your VEuPathDB account.
        </p>
        <p>
          When literature or web search is enabled, only your search query is sent to
          public scholarly indexes (Europe PMC, PubMed, Crossref, OpenAlex, Semantic
          Scholar, arXiv, bioRxiv, and medRxiv) and web search services.
        </p>
      </Section>

      <Section id="kept" title="What Strategist keeps, and who can see it">
        <p>
          Strategist stores your conversations, attached files, notes, strategy history,
          gene sets, control sets, scored analyses, saved memories, ratings, encrypted
          provider keys, monthly credit usage, and the email tied to your VEuPathDB
          account.
        </p>
        <p>
          Other researchers cannot view your conversations, gene sets, memories, or
          exports unless you explicitly create a share link. Downloadable exports are
          temporary and expire shortly after generation.
        </p>
        <p>
          To keep the service reliable, VEuPathDB operators maintain server logs and may
          inspect a conversation or strategy when troubleshooting failed runs, wrong
          answers, or bug reports, regardless of your learning preference. Viewing a
          conversation for support does not copy or share it as a test case.
        </p>
      </Section>

      <Section id="deleting" title="Deleting your data">
        <p>
          Delete any conversation from the left sidebar to move it to Recently deleted,
          where you can restore it or delete it permanently. Permanent deletion removes
          its messages, attached files, notes, strategy history, and ratings. Gene sets,
          control sets, saved memories, and the strategy itself inside your VEuPathDB
          account remain untouched unless you also delete them.
        </p>
        <p>
          You can also manage or remove saved memories under{" "}
          <SettingsTabLink tab="memory">Memory</SettingsTabLink>, remove stored API keys
          under <SettingsTabLink tab="keys">Provider keys</SettingsTabLink>, or clear
          Strategist site data under <SettingsTabLink tab="data">Data</SettingsTabLink>.
          Deleting a memory prevents Strategist from automatically recreating it later.
          Basic operational records such as monthly credit totals, error logs, and
          previously accepted de-identified test cases remain.
        </p>
      </Section>

      <Section id="learning" title="Learning from your strategies">
        <p>
          Sharing conversations to improve Strategist is optional. You choose at sign-in
          and can change your setting anytime under{" "}
          <SettingsTabLink tab="privacy">Privacy</SettingsTabLink>.
        </p>
        <p>
          When turned on, de-identified copies of finished conversations and disliked
          replies may be reviewed by the VEuPathDB team to fix bugs, sharpen search
          selection, and build evaluation tests. Names, emails, account IDs, and share
          links are stripped beforehand. Copies are never sold or used to train
          third-party AI models. Turning learning off stops new copies and removes any
          items still waiting for review.
        </p>
      </Section>

      <Section id="your-key" title="Using your own key">
        <p>
          Under <SettingsTabLink tab="keys">Provider keys</SettingsTabLink> in Settings,
          you can connect your own OpenAI, Anthropic, or Google API key. Strategist
          verifies the key once, stores it encrypted, never displays it again, and
          unlocks it only while running a reply billed to that provider.
        </p>
        <p>
          Models marked &quot;Bring your own key&quot; run exclusively on your personal
          key, and using your own key consumes no monthly Strategist credits. If a
          provider rejects your key, Strategist stops the reply rather than falling back
          to shared deployment credits. Background helper tasks (search matching, safety
          checks, titles, and memory search) continue using the deployment&apos;s OpenAI
          account.
        </p>
      </Section>

      <Section id="declined" title="When a model declines">
        <p>
          Provider safety filters occasionally block legitimate infectious-disease or
          pathogen questions. When that happens, Strategist shows a Request declined
          notice and returns your text to the message box so you can rephrase it or try
          another model. Declined prompts are not resent on later turns.
        </p>
      </Section>

      <Section id="contact" title="Questions or concerns">
        <p>
          Email the VEuPathDB team at{" "}
          <a
            href="mailto:help@veupathdb.org"
            className="text-primary underline underline-offset-2"
          >
            help@veupathdb.org
          </a>
          .
        </p>
      </Section>
    </InfoPage>
  );
}
