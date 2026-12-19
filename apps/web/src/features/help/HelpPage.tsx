import { siteShortName } from "@strategist/shared";

import { yourDataUrl } from "@/lib/routes";

import { InfoList, InfoPage, InfoSection, InternalLink } from "./InfoPage";
import { SettingsTabLink } from "./SettingsTabLink";

export function HelpPage({ siteId }: { siteId: string | null }) {
  return (
    <InfoPage title="Help">
      <InfoSection id="what" title="What Strategist does">
        <p>
          Strategist helps you design, test, and interpret VEuPathDB search strategies
          in plain English. Describe the genes or biology you want to find, and
          Strategist selects the right searches, tests candidate filters with real site
          counts, and builds a live strategy inside your account.
        </p>
        <p>Beyond building strategies, it can also:</p>
        <InfoList>
          <li>
            <strong>Compare searches with known genes:</strong> check whether candidate
            filters keep expected positive controls and drop unrelated genes, with
            explanations shown above each search table.
          </li>
          <li>
            <strong>Evaluate and refine strategies:</strong> score a step against your
            control genes, find searches that separate positives from negatives, or tune
            parameter cutoffs automatically in the background.
          </li>
          <li>
            <strong>Explore published studies:</strong> browse study variables in the
            Studies panel, run comparisons or PCA, and turn a subset of genes directly
            into a strategy step.
          </li>
          <li>
            <strong>Run statistical analysis and plots:</strong> use built-in enrichment
            tools or sandboxed Python code to visualize distributions, overlaps, and
            uploaded tables.
          </li>
          <li>
            <strong>Search scientific literature:</strong> pull papers and links
            alongside VEuPathDB evidence to ground choices and follow-up ideas.
          </li>
        </InfoList>
      </InfoSection>

      <InfoSection id="sign-in" title="Signing in and your site">
        <p>
          Sign in with your registered VEuPathDB account. Each conversation stays tied
          to the VEuPathDB site where you started it (for example PlasmoDB, ToxoDB, or
          VectorBase).
        </p>
        {siteId !== null && (
          <p>
            Here, Strategist works on {siteShortName(siteId)}. Opening a conversation
            from another site gives you a direct link to continue there.
          </p>
        )}
      </InfoSection>

      <InfoSection id="conversation" title="Working with a strategy">
        <p>
          When a strategy exists, centered tabs let you switch between{" "}
          <strong>Conversation</strong>, <strong>Gene results</strong> (a full-width
          sortable table with CSV download), and <strong>Genome view</strong>{" "}
          (chromosome-by-chromosome forward and reverse strand locations).
        </p>
        <InfoList>
          <li>
            <strong>Strategy drawer:</strong> opens horizontally at the bottom by
            default. Drag its top edge up or down to resize, expand nested branches to
            see how sub-strategies combine, and click any step&apos;s summary to view
            its full parameters. Click <strong>Vertical view</strong> to switch to the
            side panel anytime.
          </li>
          <li>
            <strong>Focus steps in conversation:</strong> click a step to focus it, or
            hold Ctrl/Cmd or Shift to select multiple steps before asking a follow-up.
          </li>
          <li>
            <strong>Clarifying questions &amp; approvals:</strong> when a request has
            important scientific trade-offs, Strategist may ask a few multiple-choice
            questions (which you can skip). Destructive actions like replacing or
            clearing a strategy always ask for confirmation first.
          </li>
          <li>
            <strong>Long-running tasks:</strong> control tests, separation runs, and
            parameter tuning continue in the background even if you close the tab.
          </li>
        </InfoList>
      </InfoSection>

      <InfoSection id="check" title="What to check">
        <p>
          Counts, gene IDs, enrichment outputs, and chromosome views come directly from
          VEuPathDB&apos;s own site queries, not from model memory. Still, an AI
          assistant can pick the wrong search, organism, or threshold for your biology.
        </p>
        <p>
          Every strategy built here is a real strategy inside your VEuPathDB account.
          Use the{" "}
          <strong>Open in {siteId !== null ? siteShortName(siteId) : "site"}</strong>{" "}
          link to inspect, edit, or re-run any step directly on the site.
        </p>
      </InfoSection>

      <InfoSection id="memory" title="Memory">
        <p>
          Strategist can remember verified strategies and preferences across
          conversations. It saves a personal preference only when you approve it. View,
          edit, or delete saved memories anytime under{" "}
          <SettingsTabLink tab="memory">Memory</SettingsTabLink> in Settings.
        </p>
      </InfoSection>

      <InfoSection id="models" title="Models, credits, and API keys">
        <p>
          Pick a model or reasoning level in Settings under{" "}
          <SettingsTabLink tab="model">Model</SettingsTabLink>. Each month includes a
          credit allowance shown next to the message box (1,000 credits = $20).
        </p>
        <p>
          To run without credit limits or unlock models labeled &quot;Bring your own
          key&quot;, add your OpenAI, Anthropic, or Google key under{" "}
          <SettingsTabLink tab="keys">Provider keys</SettingsTabLink>. Your key is
          stored encrypted and used only for that provider&apos;s replies.
        </p>
      </InfoSection>

      <InfoSection id="declined" title="When a model declines">
        <p>
          Safety filters sometimes block legitimate pathogen or biology questions. See{" "}
          <InternalLink href={yourDataUrl("declined")}>
            what Strategist does when a model declines
          </InternalLink>
          .
        </p>
      </InfoSection>

      <InfoSection id="saving" title="Saving, sharing, and exporting">
        <InfoList>
          <li>
            <strong>Share a conversation:</strong> use the share icon in the top-right
            header to create a read-only link for colleagues.
          </li>
          <li>
            <strong>Gene sets:</strong> publish saved gene sets to your VEuPathDB
            workspace or delete them directly from their card in the conversation.
          </li>
          <li>
            <strong>Slash commands:</strong> type <code>/export</code> to download your
            strategy, conversation, or gene set, and <code>/import</code> to create a
            gene set from pasted gene IDs.
          </li>
        </InfoList>
      </InfoSection>

      <InfoSection id="your-data" title="Your data">
        <p>
          For full details on what goes to AI providers, how deletion works, and how
          optional learning works, read{" "}
          <InternalLink href={yourDataUrl()}>Your data in Strategist</InternalLink>.
        </p>
      </InfoSection>
    </InfoPage>
  );
}
