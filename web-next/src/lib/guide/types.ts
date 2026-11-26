export type ContentPolicy = "strict_footage" | "hybrid_remix" | "full_ai";

export type GuideClusterId =
  | "overview"
  | "setup"
  | "source"
  | "produce"
  | "adapt"
  | "edit"
  | "publish";

export interface WorkflowStepCard {
  stepNum: number;
  title: string;
  route: string;
  routeLabel: string;
  summary: string;
  keyAction: string;
  tip?: string;
}

export interface WorkflowGuide {
  id: string;
  title: string;
  subtitle: string;
  bestFor: string;
  estimatedTime: string;
  allowedPolicies: ContentPolicy[];
  blockedReasonByPolicy?: Partial<Record<ContentPolicy, string>>;
  steps: WorkflowStepCard[];
}

export interface PageLinkHint {
  label: string;
  href: string;
  reason?: string;
}

export interface PageStepItem {
  title: string;
  detail: string;
  buttonLabel?: string;
}

export interface PageErrorItem {
  problem: string;
  fix: string;
}

export interface PageGuide {
  route: string;
  title: string;
  clusterId: GuideClusterId;
  clusterLabel: string;
  isStudio?: boolean;
  studioOrder?: number;
  studioBadge?: "Chính thức" | "Thử nghiệm";
  allowedPolicies: ContentPolicy[];
  policyNote?: string;
  purpose: string;
  doBefore: PageLinkHint[];
  prerequisites: string[];
  steps: PageStepItem[];
  outputWhere: string;
  doAfter: PageLinkHint[];
  commonErrors: PageErrorItem[];
  keywords: string;
}

export interface GlossaryItem {
  term: string;
  plainMeaning: string;
  whereUsed: string;
}

export interface FallbackBadgeGuide {
  flag: string;
  badgeText: string;
  whyItAppears: string;
  howToUpgradeRealAi: string;
  upgradeHref: string;
  upgradeLabel: string;
}

export interface CpuModelGuide {
  id: string;
  name: string;
  sizeMb: number;
  usedFor: string;
  neededWhen: string;
}

export interface TroubleshootingItem {
  symptom: string;
  cause: string;
  solution: string;
  actionHref?: string;
  actionLabel?: string;
}

export interface TelegramCommandGuide {
  command: string;
  role: "viewer" | "approver";
  description: string;
}

export interface AdvancedTopicGuide {
  id: string;
  title: string;
  summary: string;
  href: string;
  hrefLabel: string;
  whenToUse: string;
  steps: string[];
  notes: string[];
}

export interface GuideProgressStep {
  id: string;
  title: string;
  description: string;
  done: boolean;
  detail: string;
  href: string;
  cta_label: string;
}

export interface GuideProgressResponse {
  workspace_id: number;
  workspace_name: string;
  content_policy: ContentPolicy;
  completed_count: number;
  total_count: number;
  all_completed: boolean;
  steps: GuideProgressStep[];
  counts: {
    products: number;
    footage_analysed: number;
    real_shots: number;
    total_shots: number;
    characters: number;
    models_ready: number;
    videos_rendered: number;
    videos_pending: number;
    videos_approved: number;
    accounts: number;
  };
}
