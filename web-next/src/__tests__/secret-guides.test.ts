import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  SECRET_GROUPS,
  SECRET_GUIDES,
  getSecretGuide,
} from "../app/settings/secret-guides.ts";

const EXPECTED_SECRET_KEYS = [
  "GEMINI_API_KEY",
  "MUSE_API_KEY",
  "MUSE_GATEWAY_API_KEY",
  "MUSE_GATEWAY_WEBHOOK_SECRET",
  "OPENAI_API_KEY",
  "TELEGRAM_BOT_TOKEN",
  "R2_ACCOUNT_ID",
  "R2_ACCESS_KEY_ID",
  "R2_SECRET_ACCESS_KEY",
  "YOUTUBE_API_KEY",
  "GOOGLE_CLIENT_ID",
  "GOOGLE_CLIENT_SECRET",
  "APIFY_API_TOKEN",
  "FAL_API_KEY",
  "ELEVENLABS_API_KEY",
  "META_AD_LIBRARY_TOKEN",
  "THREADS_APP_ID",
  "THREADS_APP_SECRET",
  "TIKTOK_CLIENT_KEY",
  "TIKTOK_CLIENT_SECRET",
  "UI_PASSWORD",
];

describe("settings secret-guides", () => {
  it("provides a complete Vietnamese guide with steps and valid group for every known secret key", () => {
    const validGroups = new Set(SECRET_GROUPS.map((g) => g.id));
    for (const key of EXPECTED_SECRET_KEYS) {
      const guide = SECRET_GUIDES[key];
      assert.ok(guide, `Missing guide entry for ${key}`);
      assert.ok(validGroups.has(guide.group), `Invalid group for ${key}: ${guide.group}`);
      assert.ok(guide.title.trim().length > 0, `Empty title for ${key}`);
      assert.ok(guide.purpose.trim().length > 10, `Purpose too short for ${key}`);
      assert.ok(guide.steps.length >= 2, `Expected >=2 steps for ${key}`);
      if (guide.portalUrl) {
        assert.match(guide.portalUrl, /^https:\/\//, `Portal URL must be https for ${key}`);
      }
    }
  });

  it("returns a sensible fallback guide for unknown custom secret keys", () => {
    const fb = getSecretGuide("CUSTOM_XYZ_KEY", "Khóa tùy chỉnh");
    assert.equal(fb.group, "ops");
    assert.equal(fb.title, "Khóa tùy chỉnh");
    assert.ok(fb.steps.length >= 1);
  });
});
