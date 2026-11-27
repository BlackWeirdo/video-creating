import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import { fileURLToPath } from "node:url";

import {
  ADVANCED_TOPIC_GUIDES,
  ALL_PAGE_GUIDES,
  CPU_MODEL_GUIDES,
  FALLBACK_BADGE_GUIDES,
  GLOSSARY_ITEMS,
  isWorkflowAllowedForPolicy,
  PAGE_GUIDE_BY_ROUTE,
  resolvePageGuide,
  searchGuideContent,
  STUDIO_PAGE_GUIDES,
  TELEGRAM_COMMANDS,
  TROUBLESHOOTING_ITEMS,
  WORKFLOW_GUIDES,
} from "../lib/guide/index.ts";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SRC_DIR = path.resolve(__dirname, "..");

function discoverAppRoutes(dir: string, relPrefix = ""): string[] {
  const routes: string[] = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name.startsWith("_")) continue;
    const full = path.join(dir, entry.name);
    const nextRel = `${relPrefix}/${entry.name}`;
    if (entry.isDirectory()) {
      routes.push(...discoverAppRoutes(full, nextRel));
    } else if (entry.isFile() && entry.name === "page.tsx") {
      routes.push(relPrefix === "" ? "/" : relPrefix);
    }
  }
  return routes.sort();
}

function discoverNavHrefs(): string[] {
  const navSrc = fs.readFileSync(
    path.join(SRC_DIR, "config", "navigation.ts"),
    "utf-8"
  );
  const hrefs = new Set<string>();
  for (const m of navSrc.matchAll(/href:\s*"([^"]+)"/g)) {
    hrefs.add(m[1]);
  }
  return [...hrefs].sort();
}

describe("in-app Vietnamese user guide completeness", () => {
  it("covers 100% of Next.js app/page.tsx routes and navigation.ts hrefs", () => {
    const appRoutes = discoverAppRoutes(path.join(SRC_DIR, "app"));
    assert.ok(appRoutes.length >= 22, `Expected >=22 app routes, found ${appRoutes.length}`);

    for (const route of appRoutes) {
      const guide = PAGE_GUIDE_BY_ROUTE[route];
      assert.ok(guide, `Missing PageGuide entry for app route: ${route}`);
      assert.ok(guide.title.trim().length > 3, `Short title for ${route}`);
      assert.ok(guide.purpose.trim().length > 20, `Short purpose for ${route}`);
      assert.ok(guide.steps.length >= 2, `Expected >=2 steps for ${route}`);
      assert.ok(guide.outputWhere.trim().length > 10, `Short outputWhere for ${route}`);
      assert.ok(guide.allowedPolicies.length >= 1, `Missing allowedPolicies for ${route}`);
    }

    for (const href of discoverNavHrefs()) {
      const resolved = resolvePageGuide(href);
      assert.equal(resolved.route, href, `Nav href ${href} did not resolve to exact guide`);
    }
  });

  it("resolves dynamic video detail URLs and trailing slashes accurately", () => {
    assert.equal(resolvePageGuide("/videos/42").route, "/videos/[id]");
    assert.equal(resolvePageGuide("/videos/999?tab=preview").route, "/videos/[id]");
    assert.equal(resolvePageGuide("/campaigns/12").route, "/campaigns/[id]");
    assert.equal(resolvePageGuide("/settings?tab=keys").route, "/settings");
    assert.equal(resolvePageGuide("/localize/").route, "/localize");
    assert.equal(resolvePageGuide("/unknown-future-path").route, "/");
  });

  it("documents all 9 Studios in explicit order 1..9", () => {
    assert.equal(STUDIO_PAGE_GUIDES.length, 9);
    const routes = STUDIO_PAGE_GUIDES.map((s) => s.route);
    assert.deepEqual(routes, [
      "/muse",
      "/localize",
      "/news",
      "/novel",
      "/podcast",
      "/studio",
      "/batch",
      "/editor",
      "/lipsync",
    ]);
    const lipsync = PAGE_GUIDE_BY_ROUTE["/lipsync"];
    assert.equal(lipsync.studioBadge, "Thử nghiệm");
  });

  it("enforces content_policy visibility and explanations on the 5 goal-based workflows", () => {
    assert.equal(WORKFLOW_GUIDES.length, 5);
    const locWf = WORKFLOW_GUIDES.find((w) => w.id === "localize_hybrid_remix");
    assert.ok(locWf);

    const strictCheck = isWorkflowAllowedForPolicy(locWf, "strict_footage");
    assert.equal(strictCheck.allowed, false);
    assert.ok(strictCheck.reason && strictCheck.reason.includes("strict_footage"));

    assert.equal(isWorkflowAllowedForPolicy(locWf, "hybrid_remix").allowed, true);
    assert.equal(isWorkflowAllowedForPolicy(locWf, "full_ai").allowed, true);
  });

  it("includes all 11 SimulationBadge fallbacks, 8 CPU models, glossary, troubleshooting, and 16 Telegram commands", () => {
    assert.equal(ALL_PAGE_GUIDES.length, 26);
    assert.equal(FALLBACK_BADGE_GUIDES.length, 11);
    assert.equal(CPU_MODEL_GUIDES.length, 8);
    assert.ok(GLOSSARY_ITEMS.length >= 12);
    assert.ok(TROUBLESHOOTING_ITEMS.length >= 10);
    assert.equal(ADVANCED_TOPIC_GUIDES.length, 5);
    assert.equal(TELEGRAM_COMMANDS.length, 16);
    assert.equal(TELEGRAM_COMMANDS.filter((c) => c.role === "viewer").length, 5);
    assert.equal(TELEGRAM_COMMANDS.filter((c) => c.role === "approver").length, 11);
  });

  it("supports accent-insensitive Vietnamese search across workflows, pages, badges, and errors", () => {
    const res1 = searchGuideContent("viet hoa douyin");
    assert.ok(res1.totalMatches >= 2);
    assert.ok(res1.pages.some((p) => p.route === "/localize"));

    const res2 = searchGuideContent("tach canh shot");
    assert.ok(res2.pages.some((p) => p.route === "/footage"));

    const res3 = searchGuideContent("mat khau vcx");
    assert.ok(res3.troubleshooting.length >= 1);

    const res4 = searchGuideContent("tts_tone_placeholder");
    assert.equal(res4.fallbacks.length, 1);
  });
});
