import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { checkProxyHost, checkProxyMutationCsrf } from "../lib/proxy.ts";

describe("UI proxy DNS-rebinding Host allowlist & CSRF checks", () => {
  it("allows loopback Host headers and blocks arbitrary external Hosts on GET and POST", () => {
    const okGet = new Request("http://127.0.0.1:3000/api/v1/settings", {
      method: "GET",
      headers: { host: "127.0.0.1:3000" },
    });
    assert.equal(checkProxyHost(okGet), null);

    const okLocalhost = new Request("http://localhost:3000/api/v1/settings", {
      method: "GET",
      headers: { host: "localhost:3000" },
    });
    assert.equal(checkProxyHost(okLocalhost), null);

    const rebindGet = new Request("http://evil.example:3000/api/v1/settings", {
      method: "GET",
      headers: { host: "evil.example:3000" },
    });
    assert.match(checkProxyHost(rebindGet) || "", /Forbidden Host header/);

    const rebindPost = new Request("http://evil.example:3000/api/v1/backup/export", {
      method: "POST",
      headers: {
        host: "evil.example:3000",
        origin: "http://evil.example:3000",
      },
    });
    assert.match(checkProxyHost(rebindPost) || "", /Forbidden Host header/);
  });

  it("honors VIDEOCREATOR_ALLOWED_HOSTS for remote/LAN deployments", () => {
    const prev = process.env.VIDEOCREATOR_ALLOWED_HOSTS;
    try {
      process.env.VIDEOCREATOR_ALLOWED_HOSTS = "studio.internal.lan";
      const lanReq = new Request("http://studio.internal.lan:3000/api/v1/health", {
        method: "GET",
        headers: { host: "studio.internal.lan:3000" },
      });
      assert.equal(checkProxyHost(lanReq), null);
    } finally {
      if (prev === undefined) {
        delete process.env.VIDEOCREATOR_ALLOWED_HOSTS;
      } else {
        process.env.VIDEOCREATOR_ALLOWED_HOSTS = prev;
      }
    }
  });

  it("blocks cross-origin mutations and permits same-origin mutations", () => {
    const crossSite = new Request("http://127.0.0.1:3000/api/v1/settings", {
      method: "POST",
      headers: {
        host: "127.0.0.1:3000",
        "sec-fetch-site": "cross-site",
      },
    });
    assert.match(checkProxyMutationCsrf(crossSite) || "", /Sec-Fetch-Site/);

    const originMismatch = new Request("http://127.0.0.1:3000/api/v1/settings", {
      method: "PUT",
      headers: {
        host: "127.0.0.1:3000",
        origin: "http://attacker.test",
      },
    });
    assert.match(checkProxyMutationCsrf(originMismatch) || "", /Origin mismatch/);

    const sameOrigin = new Request("http://127.0.0.1:3000/api/v1/settings", {
      method: "POST",
      headers: {
        host: "127.0.0.1:3000",
        origin: "http://127.0.0.1:3000",
        "sec-fetch-site": "same-origin",
      },
    });
    assert.equal(checkProxyMutationCsrf(sameOrigin), null);
  });
});
