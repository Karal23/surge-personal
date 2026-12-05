// SPDX-License-Identifier: GPL-3.0-only
// LinkScope's anonymous state API supplies all names and billing results.
// Keep the endpoint in the installed module's local argument, not this file.
(() => {
  const title = "LinkScope · 节点流量";
  const endpoint = (typeof $argument === "string" ? $argument : "").trim();
  const cacheKey = "linkscope-panel-v1";
  const numeric = (value) => typeof value === "number" && Number.isFinite(value) && value >= 0;

  if (!/^https:\/\/[a-z0-9.-]+(?::\d+)?\/api\/v1\/state(?:\?trend=all)?$/i.test(endpoint)) {
    $done({ title, content: "请在模块参数中填写 HTTPS 只读状态接口；不要附带密码或令牌。", style: "info" });
    return;
  }

  let cached;
  try {
    const value = JSON.parse($persistentStore.read(cacheKey) || "null");
    if (value && value.endpoint === endpoint && typeof value.content === "string" && numeric(value.at)) {
      cached = value;
    }
  } catch (_) {
    // A missing or unreadable local cache does not prevent a fresh request.
  }

  function timestamp(at) {
    const date = new Date(at);
    const pad = (value) => String(value).padStart(2, "0");
    return `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
  }

  function failed(reason) {
    const content = cached
      ? `${cached.content}\n上次更新 ${timestamp(cached.at)} · ${reason}`
      : reason;
    $done({ title, content, style: "alert" });
  }

  function quota(node) {
    if (node.unlimited === true) return "不限额";
    if (!numeric(node.quotaGiB)) return "未设额度";
    if (!numeric(node.remaining)) return "待校准";
    const amount = (value) => value.toFixed(1).replace(/\.0$/, "");
    const manual = node.direction === "single" ? " · 手动计量" : "";
    return `剩 ${amount(node.remaining)} / ${amount(node.quotaGiB)} GiB${manual}`;
  }

  $httpClient.get({
    url: endpoint,
    headers: { Accept: "application/json", "User-Agent": "Surge-LinkScope/1.0" },
    timeout: 6,
    insecure: false,
    "auto-cookie": false,
    "auto-redirect": false,
  }, (error, response, body) => {
    if (error) {
      failed("连接失败");
      return;
    }
    if (!response || response.status !== 200) {
      failed(response && Number.isInteger(response.status) ? `HTTP ${response.status}` : "请求失败");
      return;
    }
    let state;
    try {
      state = JSON.parse(body);
      if (!state || !Array.isArray(state.nodes) || !numeric(state.now) || state.now === 0) throw new Error();
      if (state.nodes.some((node) => !node || typeof node !== "object")) throw new Error();
    } catch (_) {
      failed("数据格式异常");
      return;
    }
    const nodes = state.nodes.filter((node) => node.kind === "agent" || node.kind === "shared");
    const content = nodes.map((node) => {
      const name = String(node.name || node.id || "未命名节点").replace(/[\r\n\t]/g, " ");
      const offline = node.kind === "agent" && node.state !== "online" ? " · 探针离线" : "";
      return `${name}  ${quota(node)}${offline}`;
    }).join("\n") || "暂无服务器节点";
    const entry = { endpoint, content, at: state.now };
    $persistentStore.write(JSON.stringify(entry), cacheKey);
    $done({ title, content: `${content}\n更新于 ${timestamp(state.now)}`, icon: "chart.bar", "icon-color": "30B0C7" });
  });
})();
