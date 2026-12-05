// SPDX-License-Identifier: GPL-3.0-only
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");

const code = fs.readFileSync(path.join(__dirname, "../scripts/linkscope-panel.js"), "utf8");
const endpoint = "https://monitor.example.invalid/api/v1/state?trend=all";
const now = Date.UTC(2026, 11, 5, 8, 30);
const state = (nodes) => ({ now, nodes });
const host = (extra = {}) => ({
  id: "example", name: "Example", kind: "agent", state: "online",
  quotaGiB: 100, remaining: 42, usedGiB: 10, direction: "max", ...extra,
});

function run({ argument = endpoint, data = state([host()]), status = 200, error = null, cache = null } = {}) {
  const requests = [], results = [], writes = [];
  vm.runInNewContext(code, {
    $argument: argument,
    $persistentStore: { read: () => cache, write: (data, key) => writes.push({ data, key }) },
    $httpClient: { get: (request, callback) => {
      requests.push(request);
      callback(error, { status }, typeof data === "string" ? data : JSON.stringify(data));
    } },
    $done: (value) => results.push(value),
  }, { timeout: 1000 });
  assert.equal(results.length, 1);
  return { result: results[0], requests, writes };
}

test("uses LinkScope's remaining value, hides reference probes, and stores only the display", () => {
  const { result, requests, writes } = run({ data: state([
    host(), { id: "reference", name: "Reference", kind: "reference" },
  ]) });
  assert.match(result.content, /Example  剩 42 \/ 100 GiB/);
  assert.doesNotMatch(result.content, /Reference/);
  assert.equal(requests.length, 1);
  assert.equal(requests[0].url, endpoint);
  assert.equal(requests[0].insecure, false);
  assert.equal(requests[0]["auto-cookie"], false);
  assert.equal(requests[0]["auto-redirect"], false);
  assert.deepEqual(Object.keys(requests[0].headers).sort(), ["Accept", "User-Agent"]);
  assert.deepEqual(Object.keys(JSON.parse(writes[0].data)).sort(), ["at", "content", "endpoint"]);
  assert.doesNotMatch(writes[0].data, /usedGiB|quotaGiB/);
});

test("distinguishes exhausted, unknown, unlimited, manual, and offline readings", () => {
  const { result } = run({ data: state([
    host({ name: "Empty", remaining: 0 }),
    host({ name: "Unknown", remaining: null }),
    host({ name: "Unmetered", quotaGiB: null, remaining: null, unlimited: true }),
    host({ name: "Unconfigured", quotaGiB: null, remaining: null }),
    host({ name: "Manual", kind: "shared", direction: "single", remaining: 12.34 }),
    host({ name: "Offline", state: "offline" }),
  ]) });
  assert.match(result.content, /Empty  剩 0 \/ 100 GiB/);
  assert.match(result.content, /Unknown  待校准/);
  assert.match(result.content, /Unmetered  不限额/);
  assert.match(result.content, /Unconfigured  未设额度/);
  assert.match(result.content, /Manual  剩 12\.3 \/ 100 GiB · 手动计量/);
  assert.match(result.content, /Offline.*探针离线/);
});

test("connection failures retain the previous reading and never echo raw errors", () => {
  const first = run();
  const second = run({ error: "request URL contains sensitive-data", cache: first.writes[0].data });
  assert.match(second.result.content, /剩 42 \/ 100 GiB/);
  assert.match(second.result.content, /上次更新.*连接失败/);
  assert.doesNotMatch(second.result.content, /sensitive-data|example\.invalid/);
  assert.equal(second.result.style, "alert");
  assert.equal(second.writes.length, 0);
});

test("HTTP errors and malformed responses cannot replace a successful cache", () => {
  const cache = run().writes[0].data;
  for (const input of [
    { status: 403 }, { status: 302 }, { data: "<html>private error</html>" },
    { data: {} }, { data: state([null]) },
  ]) {
    const { result, writes } = run({ ...input, cache });
    assert.match(result.content, /上次更新/);
    assert.doesNotMatch(result.content, /private error/);
    assert.equal(writes.length, 0);
  }
});

test("accepts only the HTTPS anonymous state endpoint, with no embedded credentials", () => {
  for (const argument of [
    "", "{{{endpoint}}}", "http://monitor.example.invalid/api/v1/state",
    "https://user:password@monitor.example.invalid/api/v1/state",
    "https://monitor.example.invalid/api/v1/state?token=secret",
    "https://monitor.example.invalid/api/v1/admin",
  ]) {
    const { result, requests, writes } = run({ argument });
    assert.match(result.content, /请在模块参数中填写/);
    assert.doesNotMatch(result.content, /password|secret/);
    assert.equal(requests.length, 0);
    assert.equal(writes.length, 0);
  }
});

test("changing endpoints never displays another server's cached readings", () => {
  const cache = run().writes[0].data;
  const { result } = run({ argument: "https://another.example.invalid/api/v1/state", error: "failed", cache });
  assert.equal(result.content, "连接失败");
});

test("a corrupt local cache does not prevent fresh data or safe error display", () => {
  assert.match(run({ cache: "not-json" }).result.content, /剩 42/);
  assert.equal(run({ cache: "not-json", error: "failed" }).result.content, "连接失败");
});
