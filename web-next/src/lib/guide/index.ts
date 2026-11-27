import { SOURCE_AND_PRODUCE_GUIDES } from "./pages-source-produce.ts";
import { STUDIOS_AND_PUBLISH_GUIDES } from "./pages-studios-publish.ts";
import {
  ADVANCED_TOPIC_GUIDES,
  CPU_MODEL_GUIDES,
  FALLBACK_BADGE_GUIDES,
  GLOSSARY_ITEMS,
  TELEGRAM_COMMANDS,
  TROUBLESHOOTING_ITEMS,
} from "./reference-data.ts";
import type {
  AdvancedTopicGuide,
  ContentPolicy,
  FallbackBadgeGuide,
  GlossaryItem,
  PageGuide,
  TroubleshootingItem,
  WorkflowGuide,
} from "./types.ts";
import { WORKFLOW_GUIDES } from "./workflows-data.ts";

export * from "./types.ts";
export {
  ADVANCED_TOPIC_GUIDES,
  CPU_MODEL_GUIDES,
  FALLBACK_BADGE_GUIDES,
  GLOSSARY_ITEMS,
  TELEGRAM_COMMANDS,
  TROUBLESHOOTING_ITEMS,
  WORKFLOW_GUIDES,
};

export const ALL_PAGE_GUIDES: PageGuide[] = [
  ...SOURCE_AND_PRODUCE_GUIDES,
  ...STUDIOS_AND_PUBLISH_GUIDES,
];

export const STUDIO_PAGE_GUIDES: PageGuide[] = ALL_PAGE_GUIDES.filter(
  (p) => p.isStudio
).sort((a, b) => (a.studioOrder ?? 99) - (b.studioOrder ?? 99));

export const PAGE_GUIDE_BY_ROUTE: Record<string, PageGuide> = Object.fromEntries(
  ALL_PAGE_GUIDES.map((p) => [p.route, p])
);

export const POLICY_PLAIN_LABELS: Record<
  ContentPolicy,
  { short: string; summary: string }
> = {
  strict_footage: {
    short: "Hàng thật (strict_footage)",
    summary:
      "Chỉ dùng video & ảnh quay thật của shop; tự động khóa Việt hóa video ngoại, Truyện AI và Muse Storyboard.",
  },
  hybrid_remix: {
    short: "Phối trộn (hybrid_remix)",
    summary:
      "Cho phép Việt hóa video ngoại (bắt buộc tráo ≥ 1 cảnh Shot thật) và mở khóa các Studio Tin tức, Truyện, Podcast, Muse.",
  },
  full_ai: {
    short: "AI hoàn toàn (full_ai)",
    summary:
      "Mở khóa toàn bộ công cụ sáng tạo AI, Việt hóa 100% và tự tạo nền đồ họa khi chưa có cảnh quay thật.",
  },
};

export function normalizeVietnamese(input: string): string {
  return input
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .trim();
}

export function resolvePageGuide(pathname: string): PageGuide {
  const clean = (pathname || "/").split("?")[0].replace(/\/+$/, "") || "/";
  if (PAGE_GUIDE_BY_ROUTE[clean]) {
    return PAGE_GUIDE_BY_ROUTE[clean];
  }
  if (/^\/videos\/[^/]+$/.test(clean) && PAGE_GUIDE_BY_ROUTE["/videos/[id]"]) {
    return PAGE_GUIDE_BY_ROUTE["/videos/[id]"];
  }
  if (/^\/campaigns\/[^/]+$/.test(clean) && PAGE_GUIDE_BY_ROUTE["/campaigns/[id]"]) {
    return PAGE_GUIDE_BY_ROUTE["/campaigns/[id]"];
  }
  for (const guide of ALL_PAGE_GUIDES) {
    if (guide.route !== "/" && !guide.route.includes("[") && clean.startsWith(`${guide.route}/`)) {
      return guide;
    }
  }
  return PAGE_GUIDE_BY_ROUTE["/"];
}

export function isWorkflowAllowedForPolicy(
  wf: WorkflowGuide,
  policy?: string | null
): { allowed: boolean; reason?: string } {
  const p: ContentPolicy =
    policy === "hybrid_remix" || policy === "full_ai" ? policy : "strict_footage";
  if (wf.allowedPolicies.includes(p)) {
    return { allowed: true };
  }
  return {
    allowed: false,
    reason:
      wf.blockedReasonByPolicy?.[p] ||
      `Luồng này không áp dụng cho chính sách '${POLICY_PLAIN_LABELS[p].short}' của Workspace hiện tại.`,
  };
}

export function isPageAllowedForPolicy(
  page: PageGuide,
  policy?: string | null
): boolean {
  const p: ContentPolicy =
    policy === "hybrid_remix" || policy === "full_ai" ? policy : "strict_footage";
  return page.allowedPolicies.includes(p);
}

export interface GuideSearchResults {
  query: string;
  totalMatches: number;
  workflows: WorkflowGuide[];
  studios: PageGuide[];
  pages: PageGuide[];
  glossary: GlossaryItem[];
  fallbacks: FallbackBadgeGuide[];
  troubleshooting: TroubleshootingItem[];
  advanced: AdvancedTopicGuide[];
}

export function searchGuideContent(rawQuery: string): GuideSearchResults {
  const q = normalizeVietnamese(rawQuery);
  if (!q) {
    return {
      query: "",
      totalMatches: 0,
      workflows: WORKFLOW_GUIDES,
      studios: STUDIO_PAGE_GUIDES,
      pages: ALL_PAGE_GUIDES,
      glossary: GLOSSARY_ITEMS,
      fallbacks: FALLBACK_BADGE_GUIDES,
      troubleshooting: TROUBLESHOOTING_ITEMS,
      advanced: ADVANCED_TOPIC_GUIDES,
    };
  }

  const tokens = q.split(/\s+/).filter(Boolean);
  const matchesAll = (...fields: (string | undefined)[]) => {
    const haystack = normalizeVietnamese(fields.filter(Boolean).join(" "));
    return tokens.every((tk) => haystack.includes(tk));
  };

  const workflows = WORKFLOW_GUIDES.filter((w) =>
    matchesAll(
      w.title,
      w.subtitle,
      w.bestFor,
      ...w.steps.flatMap((s) => [s.title, s.routeLabel, s.summary, s.keyAction])
    )
  );

  const pages = ALL_PAGE_GUIDES.filter((p) =>
    matchesAll(
      p.route,
      p.title,
      p.clusterLabel,
      p.purpose,
      p.outputWhere,
      p.keywords,
      p.policyNote,
      ...p.prerequisites,
      ...p.steps.flatMap((s) => [s.title, s.detail, s.buttonLabel]),
      ...p.commonErrors.flatMap((e) => [e.problem, e.fix])
    )
  );

  const studios = pages.filter((p) => p.isStudio);

  const glossary = GLOSSARY_ITEMS.filter((g) =>
    matchesAll(g.term, g.plainMeaning, g.whereUsed)
  );

  const fallbacks = FALLBACK_BADGE_GUIDES.filter((f) =>
    matchesAll(f.flag, f.badgeText, f.whyItAppears, f.howToUpgradeRealAi)
  );

  const troubleshooting = TROUBLESHOOTING_ITEMS.filter((t) =>
    matchesAll(t.symptom, t.cause, t.solution)
  );

  const advanced = ADVANCED_TOPIC_GUIDES.filter((a) =>
    matchesAll(a.title, a.summary, a.whenToUse, ...a.steps, ...a.notes)
  );

  return {
    query: rawQuery,
    totalMatches:
      workflows.length +
      pages.length +
      glossary.length +
      fallbacks.length +
      troubleshooting.length +
      advanced.length,
    workflows,
    studios,
    pages,
    glossary,
    fallbacks,
    troubleshooting,
    advanced,
  };
}
