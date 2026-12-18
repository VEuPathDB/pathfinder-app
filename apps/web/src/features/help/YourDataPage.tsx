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
          With your message and its files, Strategist sends the model your last few
          messages and replies, a summary of the work so far (the strategy, the
          assistant&apos;s notes, your saved preferences and any memory it looks up),
          and what it read from VEuPathDB for this answer: search names, parameters,
          counts, gene IDs and record fields. A file goes only with the message you
          attach it to.
        </p>
        <p>
          This goes to the model&apos;s provider: OpenAI by default, Anthropic for
          Claude, or Google for Gemini. Python analysis runs in the provider&apos;s
          isolated sandbox (not VEuPathDB servers); uploads cap at 10 MiB per file (20
          MiB per message), and temporary provider files are deleted after the turn.
        </p>
        <p>Some requests go to OpenAI whichever model you pick:</p>
        <InfoList>
          <li>
            a check of your message, and of what the assistant&apos;s tools read, for
            hidden instructions, unless the deployment turns it off;
          </li>
          <li>conversation titles and summaries of long notes;</li>
          <li>
            matching what the assistant looks for to the site&apos;s searches and
            parameter values;
          </li>
          <li>
            turning memories and search words into numbers for search, with the
            text-embedding-3-large model.
          </li>
        </InfoList>
        <p>
          Each provider&apos;s own terms say what it does with this data:{" "}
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
          </ExternalLink>{" "}
          and{" "}
          <ExternalLink href="https://ai.google.dev/gemini-api/terms">
            Gemini API terms
          </ExternalLink>
          .
        </p>
      </Section>

      <Section id="other-services" title="Other services">
        <p>
          You sign in on VEuPathDB; Strategist receives your browser&apos;s sign-in
          token (never your password) to run searches and save strategies. Counting may
          create and delete a temporary strategy in your account.
        </p>
        <p>
          If literature and web search are enabled, search queries go to our search
          service (DuckDuckGo, Mojeek, Yahoo, Startpage, Google) and to Europe PMC,
          Crossref, OpenAlex, Semantic Scholar, PubMed, arXiv, bioRxiv, and medRxiv.
        </p>
      </Section>

      <Section id="kept" title="What Strategist keeps, and who can see it">
        <p>
          This deployment&apos;s database keeps your conversations with their files and
          notes, the strategies Strategist built and their history, your gene sets,
          control sets, scored runs, audits, memories and ratings, your sealed provider
          keys, your monthly spend and the email address of your VEuPathDB account.
        </p>
        <p>
          Each message you send, and each background task, waits in a queue with its
          request, its files and your sign-in token. The queue entry is deleted when the
          work ends. An audit keeps your sign-in token sealed while it runs and erases
          it when it stops. A file you export can be downloaded for 10 minutes and is
          then deleted.
        </p>
        <p>
          Server logs record your account ID with each event. If the deployment turns on
          detailed traces, they hold your messages and replies.
        </p>
        <p>
          Other researchers cannot open your conversations, gene sets, memories or
          exports. This deployment&apos;s operators can read its database and logs.
        </p>
        <p>
          Whatever you choose for learning, people on the Strategist team may read a
          conversation, its strategy and the logs of its turns to find and fix a
          problem, for example when a turn fails, an answer is wrong, or you report
          something. Reading a conversation for this does not copy it, keep it as a test
          case or share it.
        </p>
      </Section>

      <Section id="deleting" title="Deleting your data">
        <p>
          Delete a conversation from the conversation list. It moves to Recently
          deleted, where you can restore it. Delete permanently, in Recently deleted,
          removes its messages, files, notes, strategy history, ratings and any copy
          waiting for review. It keeps the gene sets, control sets and audits made in
          the conversation, your memories, and the strategy in your VEuPathDB account.
        </p>
        <p>
          Ticking to also delete the site strategy deletes at once. Settings deletes
          memories (<SettingsTabLink tab="memory">Memory</SettingsTabLink>), keys (
          <SettingsTabLink tab="keys">Provider keys</SettingsTabLink>, keeping last 4
          chars), or site data (<SettingsTabLink tab="data">Data</SettingsTabLink>). A
          deleted memory leaves a fingerprint of its content, so that Strategist does
          not save it again on its own. Monthly spend, email, logs, traces, and accepted
          test cases remain.
        </p>
      </Section>

      <Section id="learning" title="Learning from your strategies">
        <p>
          This is your choice, set at sign-in and changeable under{" "}
          <SettingsTabLink tab="privacy">Privacy</SettingsTabLink>. Nothing is copied
          until you see this version&apos;s notice. When on, Strategist may use
          anonymized copies of finished conversations (and disliked replies) to review
          answers, fix bugs, build test cases, improve instructions and search
          selection, share examples, and report aggregate findings. Copies never carry
          your name, account, or conversation link, and are not sold or used to train
          provider models. Emails and URL credentials are stripped before human review.
        </p>
        <p>
          Any new use updates this page and re-prompts you. Turning learning off deletes
          pending review copies; already-accepted copies stay without your account.
        </p>
      </Section>

      <Section id="your-key" title="Using your own key">
        <p>
          Add a key in Settings, on the{" "}
          <SettingsTabLink tab="keys">Provider keys</SettingsTabLink> tab. Strategist
          checks it with one short request, stores it sealed and never shows it again.
          It opens the key only when a reply starts, in the part of Strategist that runs
          the assistant, and only for that reply. It sends the key only to its provider.
        </p>
        <p>
          Your key pays for that provider&apos;s models. The check for hidden
          instructions, the matching of searches and values, and the numbers for search
          always run on the deployment&apos;s OpenAI account. If the provider refuses
          your key, the reply stops. Strategist does not use its own key instead. Claude
          Sonnet 5.5 and Claude Opus 5.5 run only on your own Anthropic key.
        </p>
      </Section>

      <Section id="declined" title="When a model declines">
        <p>
          Provider safety filters sometimes block a legitimate research question.
          Strategist then shows a Request declined notice and puts your words back in
          the message box, so you can rephrase them or pick another model. No later turn
          sends the declined message, but it was already sent once, and it stays in the
          stored record until you delete the conversation.
        </p>
      </Section>

      <Section id="contact" title="Questions or concerns">
        <p>
          Write to the VEuPathDB team at{" "}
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
