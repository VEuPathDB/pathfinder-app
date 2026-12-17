/**
 * The public type surface of @strategist/shared: names re-exported from the
 * Kubb-generated OpenAPI types, plus the few concepts OpenAPI does not model
 * (the site catalog, the data-part kind map, UI-only unions).
 */

import type {
  AuditStartCard,
  AuthStatusResponse,
  BackgroundTaskStarted,
  CodeExecutionImage,
  CodeExecutionPart,
  CodeExecutionStatus,
  ColocationParams,
  CombineOp,
  ControlSetSummary,
  ControlTestResults,
  CreateConversationRequest,
  DraftFlag,
  DraftFlagKind,
  DraftSampleRecord,
  DraftSnapshot,
  DraftStepSummary,
  FocusedStepBadge,
  FocusedStepsPayload,
  EdaAnalysisState,
  EdaDistributionSeries,
  EdaEntityCount,
  EdaPcaPart,
  EdaStatisticsPart,
  EdaSubsetPreviewPart,
  EdaVizPart,
  EdaVolcanoPoint,
  ExecutionPlan,
  ExecutionPlanStep,
  PlanExecutePair,
  PlanStepStatus,
  ControlEnrichment,
  ControlSetEvidence,
  ControlTestEvidence,
  LeafContribution,
  MeasuredCriterion,
  OfferedLeaf,
  SeparationOffer,
  SeparationReport,
  SkippedCriterion,
  ReadFact,
  ComparisonFact,
  ControlResultFact,
  ListedFact,
  ListedRecord,
  MembershipFact,
  SavedSetFact,
  SourceFact,
  StepFact,
  TurnFacts,
  GeneSet as GeneSetStreamPart,
  GeneSetResponse,
  GraphCleared,
  GraphSnapshot,
  ListedGeneSet,
  ListedGeneSets,
  MemoryCreateRequest,
  MemoryEditRequest,
  MemoryItem,
  MemorySetting,
  AccountReads,
  AlwaysAccountReads,
  MemoryListResponse,
  MemorySearchResponse,
  MemoryValue,
  ModelCatalogEntryResponse,
  ModelProvider,
  OpenConversationRequest,
  OpenConversationResponse,
  OrganismShare,
  DataNoticeContinue,
  DataStatementVersion,
  PrivacySettings,
  PrivacyUpdate,
  VariantComparison,
  ColumnTally,
  VariantResult,
  ScoredComparison,
  ScoredVariant,
  ReasoningEffort,
  RecalledMemoriesPayload,
  RecalledMemory,
  ScratchpadUpdatedPayload,
  SiteResponse,
  StepResponse,
  LeadUsagePayload,
  StrategyAst,
  StrategyChange,
  GeneMoves,
  ChangeKind,
  ChangeRow,
  HeadlineClause,
  VersionStep,
  StepMark,
  StrategyStepNode,
  UserQuestionAnswer,
  VdiPublication,
  VdiPublicationRequest,
  VdiPublicationStatus,
  VdiVisibility,
  TurnStatusPayload,
  TurnStoppedPayload,
  TurnFailedPayload,
  TurnWithdrawnPayload,
  ReplyLinks,
  FollowUpRow,
  FollowUpRows,
  WorkLine,
  WorkLines,
  CallStatus,
  ResultLine,
  SavedMemoryEvent,
  ConversationTitlePayload,
  ConversationResponse,
  TaskCompleted,
  TaskListItem,
  TaskListResponse,
  TaskProgress as TaskProgressStreamPart,
  TestedParameter,
  TierListResponse,
  ToolApprovalPayload,
  ToolSummaryPayload,
  TurnUsage,
  UpdateConversationRequest,
} from "./generated/types/index";
import { dataStatementVersionEnum } from "./generated/types/index";

export type ModelCatalogEntry = ModelCatalogEntryResponse;
export type {
  ConversationResponse,
  CreateConversationRequest,
  OpenConversationRequest,
  OpenConversationResponse,
  UpdateConversationRequest,
};
export type {
  VdiPublication,
  VdiPublicationRequest,
  VdiPublicationStatus,
  VdiVisibility,
};

export type { ColocationParams };

export type Step = StepResponse;
export type GeneSet = GeneSetResponse;

export type Strategy = Omit<ConversationResponse, "steps" | "isSaved"> & {
  steps: StepResponse[];
  isSaved: boolean;
};

export type { AuthStatusResponse };

export { combineOpEnum } from "./generated/types/index";
export type { CombineOp };

export type { StrategyAst, StrategyStepNode, SiteResponse };

interface SiteName {
  id: string;
  name: string;
}

/** The site's short name. */
export function siteShortName(siteId: string): string {
  const site = VEUPATHDB_SITES.find((s) => s.id === siteId);
  return site?.name ?? siteId;
}

/** The site names the UI shows, for a label with no live site list at hand. */
const VEUPATHDB_SITES: SiteName[] = [
  {
    id: "veupathdb",
    name: "VEuPathDB",
  },
  {
    id: "plasmodb",
    name: "PlasmoDB",
  },
  {
    id: "toxodb",
    name: "ToxoDB",
  },
  {
    id: "cryptodb",
    name: "CryptoDB",
  },
  {
    id: "giardiadb",
    name: "GiardiaDB",
  },
  {
    id: "amoebadb",
    name: "AmoebaDB",
  },
  {
    id: "microsporidiadb",
    name: "MicrosporidiaDB",
  },
  {
    id: "piroplasmadb",
    name: "PiroplasmaDB",
  },
  {
    id: "tritrypdb",
    name: "TriTrypDB",
  },
  {
    id: "trichdb",
    name: "TrichDB",
  },
  {
    id: "helminthdb",
    name: "HelminthDB",
  },
  {
    id: "fungidb",
    name: "FungiDB",
  },
  {
    id: "hostdb",
    name: "HostDB",
  },
  {
    id: "vectorbase",
    name: "VectorBase",
  },
  {
    id: "orthomcl",
    name: "OrthoMCL",
  },
];

export type { ModelProvider, ReasoningEffort };

export type StepKind = "search" | "transform" | "combine";

export type MemoryKind = MemoryValue["kind"];
export type {
  MemoryValue,
  AccountReads,
  AlwaysAccountReads,
  MemorySetting,
  MemoryItem,
  MemoryListResponse,
  MemorySearchResponse,
  MemoryCreateRequest,
  MemoryEditRequest,
  RecalledMemoriesPayload,
  RecalledMemory,
  SavedMemoryEvent,
};

export type {
  DataNoticeContinue,
  DataStatementVersion,
  PrivacySettings,
  PrivacyUpdate,
};

function theOnlyVersion(versions: DataStatementVersion[]): DataStatementVersion {
  const [only, ...rest] = versions;
  if (only === undefined || rest.length > 0) {
    throw new Error("The data statement has exactly one current version.");
  }
  return only;
}

export const DATA_STATEMENT_VERSION: DataStatementVersion = theOnlyVersion(
  Object.values(dataStatementVersionEnum),
);

export type { TaskListItem, TaskListResponse };

export type {
  StrategyChange,
  GeneMoves,
  ChangeKind,
  ChangeRow,
  HeadlineClause,
  VersionStep,
  StepMark,
  FollowUpRow,
  FollowUpRows,
  WorkLine,
  WorkLines,
  CallStatus,
  ResultLine,
  GraphSnapshot,
  GraphCleared,
  DraftFlag,
  DraftFlagKind,
  DraftSampleRecord,
  DraftSnapshot,
  DraftStepSummary,
  FocusedStepBadge,
  FocusedStepsPayload,
  OrganismShare,
  VariantComparison,
  ColumnTally,
  VariantResult,
  ScoredComparison,
  ScoredVariant,
  BackgroundTaskStarted,
  TaskCompleted,
  TurnUsage,
  ControlTestResults,
  ControlSetSummary,
  TestedParameter,
  ControlEnrichment,
  ControlSetEvidence,
  ControlTestEvidence,
  LeafContribution,
  MeasuredCriterion,
  OfferedLeaf,
  SeparationOffer,
  SeparationReport,
  SkippedCriterion,
  ReadFact,
  ComparisonFact,
  ControlResultFact,
  ListedFact,
  ListedRecord,
  MembershipFact,
  SavedSetFact,
  SourceFact,
  StepFact,
  TurnFacts,
};
export type GeneSetPart = GeneSetStreamPart;
export type { ListedGeneSet, ListedGeneSets };
export type TaskProgressChunk = TaskProgressStreamPart;

export type {
  EdaAnalysisState,
  EdaDistributionSeries,
  EdaEntityCount,
  EdaPcaPart,
  EdaStatisticsPart,
  EdaVolcanoPoint,
};
export type EdaSubsetPreview = EdaSubsetPreviewPart;
export type EdaViz = EdaVizPart;

export type {
  CodeExecutionImage,
  CodeExecutionPart,
  CodeExecutionStatus,
  ExecutionPlan,
  ExecutionPlanStep,
  PlanExecutePair,
  PlanStepStatus,
  TierListResponse,
};

// Data-part kind to payload mapping. The renderer map is total over
// KnownDataPartKind, so a kind added here with no renderer fails to compile.

type DataConversationTitlePayload = ConversationTitlePayload;

export type DataLeadUsagePayload = LeadUsagePayload;

export interface UserQuestionAnswersPayload {
  toolCallId: string;
  answers: UserQuestionAnswer[];
}

/** One citable source behind a research result, addressable by its url. */
export interface ResearchSourceRef {
  id: string;
  url: string;
  title?: string;
}

/**
 * The whole return value of a served research tool. One part serves both
 * tools, so only the fields they share are read here.
 */
export interface ResearchSourcesPayload {
  query: string;
  sources?: ResearchSourceRef[];
}

export type KnownDataPartKind =
  | "data-facts"
  | "data-background-task-started"
  | "data-task-progress"
  | "data-task-completed"
  | "data-control-test-results"
  | "data-separation-result"
  | "data-graph-snapshot"
  | "data-graph-cleared"
  | "data-draft-snapshot"
  | "data-variant-comparison"
  | "data-column-tally"
  | "data-scored-comparison"
  | "data-memory-retrieved"
  | "data-memory-saved"
  | "data-gene-set"
  | "data-gene-set-list"
  | "data-strategy-change"
  | "data-focused-steps"
  | "data-user-question-answers"
  | "data-conversation-title"
  | "data-scratchpad-updated"
  | "data-turn-usage"
  | "data-turn-status"
  | "data-turn-stopped"
  | "data-turn-failed"
  | "data-turn-withdrawn"
  | "data-reply-links"
  | "data-follow-ups"
  | "data-work-lines"
  | "data-result-line"
  | "data-code-execution"
  | "data-execution-plan"
  | "data-lead-usage"
  | "data-tool-summary"
  | "data-tool-approval"
  | "data-audit-start"
  | "data-eda.analysis-state"
  | "data-eda.subset-preview"
  | "data-eda.viz"
  | "data-eda.pca"
  | "data-eda.statistics"
  | "data-research.sources";

/**
 * Kinds this app renders, plus whatever another assistant registers. An
 * unknown kind type-checks here and reaches the fallback renderer at runtime.
 */
export type DataPartKind = KnownDataPartKind | (string & {});

export interface DataPartPayloadMap {
  "data-facts": TurnFacts;
  "data-background-task-started": BackgroundTaskStarted;
  "data-task-progress": TaskProgressStreamPart;
  "data-task-completed": TaskCompleted;
  "data-control-test-results": ControlTestResults;
  "data-separation-result": SeparationReport;
  "data-graph-snapshot": GraphSnapshot;
  "data-graph-cleared": GraphCleared;
  "data-draft-snapshot": DraftSnapshot;
  "data-variant-comparison": VariantComparison;
  "data-column-tally": ColumnTally;
  "data-scored-comparison": ScoredComparison;
  "data-memory-retrieved": RecalledMemoriesPayload;
  "data-memory-saved": SavedMemoryEvent;
  "data-gene-set": GeneSetStreamPart;
  "data-gene-set-list": ListedGeneSets;
  "data-strategy-change": StrategyChange;
  "data-focused-steps": FocusedStepsPayload;
  "data-user-question-answers": UserQuestionAnswersPayload;
  "data-conversation-title": DataConversationTitlePayload;
  "data-scratchpad-updated": ScratchpadUpdatedPayload;
  "data-turn-usage": TurnUsage;
  "data-turn-status": TurnStatusPayload;
  "data-turn-stopped": TurnStoppedPayload;
  "data-turn-failed": TurnFailedPayload;
  "data-turn-withdrawn": TurnWithdrawnPayload;
  "data-reply-links": ReplyLinks;
  "data-follow-ups": FollowUpRows;
  "data-work-lines": WorkLines;
  "data-result-line": ResultLine;
  "data-code-execution": CodeExecutionPart;
  "data-execution-plan": ExecutionPlan;
  "data-lead-usage": DataLeadUsagePayload;
  "data-tool-summary": ToolSummaryPayload;
  "data-tool-approval": ToolApprovalPayload;
  "data-audit-start": AuditStartCard;
  "data-eda.analysis-state": EdaAnalysisState;
  "data-eda.subset-preview": EdaSubsetPreviewPart;
  "data-eda.viz": EdaVizPart;
  "data-eda.pca": EdaPcaPart;
  "data-eda.statistics": EdaStatisticsPart;
  "data-research.sources": ResearchSourcesPayload;
}
