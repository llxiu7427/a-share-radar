/* A股策略选股器 前端逻辑 */
"use strict";

const $ = (id) => document.getElementById(id);
const api = async (url, opts) => {
  const r = await fetch(url, opts);
  if (!r.ok) {
    let msg = `HTTP ${r.status}`;
    try { msg = (await r.json()).detail || msg; } catch (e) { /* ignore */ }
    throw new Error(msg);
  }
  return r.json();
};
const post = (url, body) => api(url, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

function toast(msg, isErr) {
  const t = document.createElement("div");
  t.className = "toast" + (isErr ? " err" : "");
  t.textContent = msg;
  $("toastBox").appendChild(t);
  setTimeout(() => t.remove(), 4200);
}

const fmt = (v, d = 2) => (v === null || v === undefined || Number.isNaN(v)) ? "—" : Number(v).toFixed(d);

/* ---------------- 策略库与条件链 ---------------- */
let STRATS = [];
const state = { chain: [] };  // [{id, params, op}]  op 指与上一条的连接

function paramSummary(s, params) {
  const parts = [];
  for (const p of s.params) {
    const v = params[p.key];
    if (p.type === "bool") { if (v) parts.push(p.label); continue; }
    if (p.key === "mode") { parts.push(p.options.find(o => o.value === v)?.label || v); continue; }
    parts.push(`${p.label}=${v}`);
  }
  return parts.slice(0, 3).join(" · ");
}

function renderLibrary() {
  const groups = {};
  for (const s of STRATS) (groups[s.category] ||= []).push(s);
  const box = $("libGroups");
  box.innerHTML = "";
  for (const [cat, list] of Object.entries(groups)) {
    const g = document.createElement("div");
    g.className = "lib-group";
    g.innerHTML = `<div class="lib-group-title">${cat}</div>`;
    for (const s of list) {
      const el = document.createElement("div");
      el.className = "strat";
      el.dataset.id = s.id;
      el.innerHTML = `
        <div class="strat-head">
          <input type="checkbox">
          <span class="strat-name">${s.name}</span>
        </div>
        <div class="strat-desc">${s.description}</div>
        <div class="strat-params"></div>`;
      const cb = el.querySelector("input");
      const pbox = el.querySelector(".strat-params");
      for (const p of s.params) {
        const row = document.createElement("div");
        row.className = "param-row";
        if (p.type === "bool") {
          row.innerHTML = `<label><input type="checkbox" data-k="${p.key}" ${p.default ? "checked" : ""}> ${p.label}</label>`;
        } else if (p.type === "select") {
          row.innerHTML = `<label>${p.label}</label><select data-k="${p.key}">
            ${p.options.map(o => `<option value="${o.value}" ${o.value === p.default ? "selected" : ""}>${o.label}</option>`).join("")}</select>`;
        } else {
          const step = p.step || (p.type === "int" ? 1 : 0.1);
          row.innerHTML = `<label>${p.label}</label>
            <input type="number" data-k="${p.key}" value="${p.default}" min="${p.min ?? ""}" max="${p.max ?? ""}" step="${step}">`;
        }
        pbox.appendChild(row);
      }
      cb.addEventListener("change", () => {
        if (cb.checked) addToChain(s.id); else removeFromChain(s.id);
      });
      el.querySelector(".strat-head").addEventListener("click", (e) => {
        if (e.target !== cb) cb.click();
      });
      pbox.addEventListener("change", () => {
        const item = state.chain.find(c => c.id === s.id);
        if (item) item.params = readParams(s, pbox);
        renderChain();
      });
      g.appendChild(el);
    }
    box.appendChild(g);
  }
}

function readParams(s, pbox) {
  const out = {};
  for (const p of s.params) {
    const inp = pbox.querySelector(`[data-k="${p.key}"]`);
    if (!inp) continue;
    if (p.type === "bool") out[p.key] = inp.checked;
    else if (p.type === "int") out[p.key] = parseInt(inp.value, 10) || p.default;
    else if (p.type === "float") out[p.key] = parseFloat(inp.value) || p.default;
    else out[p.key] = inp.value;
  }
  return out;
}

function addToChain(id) {
  if (state.chain.find(c => c.id === id)) return;
  const s = STRATS.find(x => x.id === id);
  const params = {};
  for (const p of s.params) params[p.key] = p.default;
  state.chain.push({ id, params, op: "AND" });
  syncCheckboxes(); renderChain();
}

function removeFromChain(id) {
  state.chain = state.chain.filter(c => c.id !== id);
  syncCheckboxes(); renderChain();
}

function syncCheckboxes() {
  for (const el of document.querySelectorAll(".strat")) {
    const cb = el.querySelector(".strat-head input");
    cb.checked = !!state.chain.find(c => c.id === el.dataset.id);
    el.classList.toggle("on", cb.checked);
  }
}

function renderChain() {
  const box = $("chainBox");
  box.innerHTML = "";
  if (!state.chain.length) {
    box.innerHTML = `<div id="chainEmpty" class="empty">还没有选择策略 —— 在左侧策略库中勾选</div>`;
    return;
  }
  state.chain.forEach((item, i) => {
    const s = STRATS.find(x => x.id === item.id);
    const wrap = document.createElement("div");
    wrap.className = "chain-item";
    let html = "";
    if (i > 0) {
      html += `<div class="chain-ops">
        <select class="op">${["AND", "OR"].map(o => `<option ${item.op === o ? "selected" : ""}>${o}</option>`).join("")}</select>
      </div>`;
    }
    html += `<div class="chain-chip">
        <span class="mv up-mv" title="上移">▲</span>
        <span class="mv dn-mv" title="下移">▼</span>
        <b>${s.name}</b>
        <span class="param-sum">${paramSummary(s, item.params)}</span>
        <span class="rm" title="移除">✕</span>
      </div>`;
    wrap.innerHTML = html;
    const opSel = wrap.querySelector(".op");
    if (opSel) opSel.addEventListener("change", () => { item.op = opSel.value; });
    wrap.querySelector(".rm").addEventListener("click", () => removeFromChain(item.id));
    wrap.querySelector(".up-mv").addEventListener("click", () => moveChain(i, -1));
    wrap.querySelector(".dn-mv").addEventListener("click", () => moveChain(i, 1));
    box.appendChild(wrap);
  });
}

function moveChain(i, dir) {
  const j = i + dir;
  if (j < 0 || j >= state.chain.length) return;
  [state.chain[i], state.chain[j]] = [state.chain[j], state.chain[i]];
  renderChain();
}

/* ---------------- 选股 ---------------- */
let lastResults = [];
let sortKey = null, sortAsc = true;

function collectConfig() {
  return {
    logic: state.chain.map(c => ({ strategy: c.id, params: c.params, op: c.op })),
    filters: {
      exclude_st: $("fExcludeST").checked,
      exclude_bj: $("fExcludeBJ").checked,
      min_listed_days: parseInt($("fMinDays").value, 10) || 60,
      min_price: parseFloat($("fMinPrice").value) || 0,
      max_price: parseFloat($("fMaxPrice").value) || 0,
      limit: parseInt($("fLimit").value, 10) || 300,
    },
  };
}

async function runScreen() {
  const btn = $("btnRun");
  btn.disabled = true;
  btn.textContent = "筛选中…";
  try {
    const data = await post("/api/screen", collectConfig());
    lastResults = data.results;
    sortKey = null;
    $("runStats").textContent =
      `扫描 ${data.stats.scanned} 只 · 命中 ${data.stats.hit} 只 · 用时 ${data.stats.elapsed}s`;
    $("resultCount").textContent = `显示 ${data.stats.shown} 条（按命中策略数排序）`;
    renderTable();
    if (!data.results.length) toast("没有股票命中当前条件，可放宽参数试试");
  } catch (e) {
    toast("选股失败：" + e.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = "开始选股";
  }
}

function renderTable() {
  const tbody = document.querySelector("#resultTable tbody");
  const empty = $("tableEmpty");
  const rows = [...lastResults];
  if (sortKey) {
    rows.sort((a, b) => {
      const va = a[sortKey], vb = b[sortKey];
      const na = va === null || va === undefined ? -Infinity : va;
      const nb = vb === null || vb === undefined ? -Infinity : vb;
      return (sortAsc ? 1 : -1) * (na < nb ? -1 : na > nb ? 1 : 0);
    });
  }
  tbody.innerHTML = "";
  empty.classList.toggle("hidden", rows.length > 0);
  for (const r of rows) {
    const tr = document.createElement("tr");
    const cls = (r.change_pct ?? 0) >= 0 ? "up" : "down";
    tr.innerHTML = `
      <td>${r.code}</td><td>${r.name}</td>
      <td>${fmt(r.price)}</td>
      <td class="${cls}">${r.change_pct >= 0 ? "+" : ""}${fmt(r.change_pct)}</td>
      <td>${fmt(r.turnover)}</td><td>${fmt(r.vol_ratio)}</td>
      <td>${fmt(r.pe)}</td><td>${fmt(r.mktcap, 1)}</td>
      <td><div class="hit-chips">${r.hits.map(h =>
        `<span class="hit-chip" title="${sigSummary(r.signals[h])}">${stratName(h)}</span>`).join("")}</div></td>`;
    tr.addEventListener("click", () => openDrawer(r));
    tbody.appendChild(tr);
  }
}

const stratName = (id) => STRATS.find(s => s.id === id)?.name || id;
function sigSummary(sig) {
  if (!sig) return "";
  return [sig.summary, ...Object.entries(sig.signals).map(([k, v]) => `${k}:${v}`)].join(" | ");
}

document.querySelectorAll("#resultTable th[data-k]").forEach(th => {
  th.classList.add("sortable");
  th.addEventListener("click", () => {
    const k = th.dataset.k;
    if (sortKey === k) sortAsc = !sortAsc;
    else { sortKey = k; sortAsc = k === "code"; }
    renderTable();
  });
});

/* ---------------- K线抽屉 ---------------- */
let chart = null;

async function openDrawer(r) {
  $("drawerName").textContent = r.name;
  $("drawerCode").textContent = `${r.code} · 现价 ${fmt(r.price)} (${r.change_pct >= 0 ? "+" : ""}${fmt(r.change_pct)}%)`;
  const sigBox = $("drawerSignals");
  sigBox.innerHTML = "";
  for (const id of r.hits) {
    const sig = r.signals[id];
    if (!sig) continue;
    const b = document.createElement("div");
    b.className = "signal-block";
    b.innerHTML = `<div class="signal-title">◆ ${stratName(id)}</div>
      <div class="signal-kv">${sig.summary}<br>
      ${Object.entries(sig.signals).map(([k, v]) => `<b>${k}</b> ${v}`).join(" · ")}</div>`;
    sigBox.appendChild(b);
  }
  $("drawerMask").classList.remove("hidden");
  $("drawer").classList.remove("hidden");
  try {
    const data = await api(`/api/kline/${r.code}?days=250`);
    renderKline(data);
  } catch (e) {
    toast("K线加载失败：" + e.message, true);
  }
}

function closeDrawer() {
  $("drawerMask").classList.add("hidden");
  $("drawer").classList.add("hidden");
  if (chart) { chart.dispose(); chart = null; }
}

function renderKline(data) {
  if (!window.echarts) { toast("图表库未加载（网络受限）", true); return; }
  if (chart) chart.dispose();
  chart = window.echarts.init($("klineChart"), "dark");
  const ups = [], downs = [];
  const cats = data.dates.map((d, i) => {
    (data.ohlc[i][1] >= data.ohlc[i][0] ? ups : downs).push(i);
    return d;
  });
  const series = [{
    name: "K线", type: "candlestick", data: data.ohlc,
    itemStyle: { color: "#ef5350", color0: "#26a69a", borderColor: "#ef5350", borderColor0: "#26a69a" },
  }];
  for (const n of [5, 10, 20, 60]) {
    series.push({ name: `MA${n}`, type: "line", data: data.ma[String(n)], smooth: true,
      showSymbol: false, lineStyle: { width: 1 } });
  }
  series.push({
    name: "成交量", type: "bar", xAxisIndex: 1, yAxisIndex: 1,
    data: data.volume.map((v, i) => ({ value: v,
      itemStyle: { color: ups.includes(i) ? "#ef5350" : "#26a69a", opacity: .65 } })),
  });
  chart.setOption({
    animation: false,
    backgroundColor: "transparent",
    tooltip: { trigger: "axis", axisPointer: { type: "cross" } },
    legend: { data: ["K线", "MA5", "MA10", "MA20", "MA60"], textStyle: { color: "#8b97b3" }, top: 0 },
    grid: [{ left: 55, right: 18, top: 34, height: "62%" },
           { left: 55, right: 18, top: "78%", height: "14%" }],
    xAxis: [
      { type: "category", data: cats, boundaryGap: true,
        axisLine: { lineStyle: { color: "#26304a" } }, axisLabel: { color: "#8b97b3" } },
      { type: "category", gridIndex: 1, data: cats, axisLabel: { show: false }, axisLine: { lineStyle: { color: "#26304a" } } },
    ],
    yAxis: [
      { scale: true, splitLine: { lineStyle: { color: "#1c2438" } }, axisLabel: { color: "#8b97b3" } },
      { gridIndex: 1, splitNumber: 2, axisLabel: { color: "#8b97b3" }, splitLine: { show: false } },
    ],
    dataZoom: [
      { type: "inside", xAxisIndex: [0, 1], start: 40, end: 100 },
      { type: "slider", xAxisIndex: [0, 1], bottom: 0, height: 16,
        textStyle: { color: "#8b97b3" }, borderColor: "#26304a" },
    ],
    series,
  });
  window.addEventListener("resize", () => chart && chart.resize());
}

$("drawerClose").addEventListener("click", closeDrawer);
$("drawerMask").addEventListener("click", closeDrawer);
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });

/* ---------------- 参数寻优（历史回测） ---------------- */
let btLastResult = null;
let btPoll = null;

function initBacktest() {
  const sel = $("btStrategy");
  sel.innerHTML = STRATS.map(s => `<option value="${s.id}">${s.name}</option>`).join("");
}

function btParamsCompact(stratId, params) {
  const s = STRATS.find(x => x.id === stratId);
  return s.params.map(p => {
    const v = params[p.key];
    const label = p.label.replace(/\(.*?\)/g, "").replace(/[（）]/g, "");
    if (p.type === "bool") return v ? label : "";
    if (p.type === "select") return `${label}=${p.options.find(o => o.value === v)?.label || v}`;
    return `${label}=${v}`;
  }).filter(Boolean).join("，");
}

async function runBacktest() {
  const btn = $("btnBacktest");
  btn.disabled = true;
  btn.textContent = "回测中…";
  $("btResult").classList.add("hidden");
  $("btProgress").textContent = "";
  try {
    await post("/api/backtest", {
      strategy: $("btStrategy").value,
      horizon: parseInt($("btHorizon").value, 10),
      top_n: 20,
    });
    if (btPoll) clearInterval(btPoll);
    btPoll = setInterval(async () => {
      try {
        const st = await api("/api/backtest/status");
        if (st.status === "running") {
          $("btProgress").textContent =
            `扫描中 ${st.done}/${st.total} · ${st.current || ""} · 用时${st.elapsed}s`;
        } else {
          clearInterval(btPoll);
          if (st.status === "done" && st.result) {
            btLastResult = st.result;
            $("btProgress").textContent = `用时 ${st.elapsed}s · ${st.message}`;
            renderBtResults();
          } else if (st.status === "error") {
            $("btProgress").textContent = "";
            toast("回测失败：" + (st.error || "未知错误"), true);
          }
          btn.disabled = false;
          btn.textContent = "开始回测";
        }
      } catch (e) { /* ignore */ }
    }, 1000);
  } catch (e) {
    toast("无法启动回测：" + e.message, true);
    btn.disabled = false;
    btn.textContent = "开始回测";
  }
}

function renderBtResults() {
  const res = btLastResult;
  if (!res) return;
  $("btResult").classList.remove("hidden");
  const b = res.baseline;
  $("btBaseline").innerHTML =
    `全市场基准（任意一天买入、持有${res.horizon}日）：样本 <b>${b.signals.toLocaleString()}</b> · ` +
    `胜率 <b>${b.win_rate}%</b> · 胜率&gt;2% <b>${b.win_rate2}%</b> · ` +
    `平均收益 <b>${b.avg_ret >= 0 ? "+" : ""}${b.avg_ret}%</b> · 中位 <b>${b.median_ret}%</b>`;
  const onlyStable = $("btStableOnly").checked;
  const rows = onlyStable ? res.combos.filter(c => c.stable) : res.combos;
  const tbody = document.querySelector("#btTable tbody");
  tbody.innerHTML = "";
  rows.forEach((c, i) => {
    const tag = c.stable
      ? `<span class="tag-ok">稳定</span>`
      : (c.signals < 50 ? `<span class="tag-warn">样本少</span>` : "");
    const pf = c.profit_factor === null ? "∞" : c.profit_factor;
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${i + 1}</td>
      <td class="param-cell">${btParamsCompact($("btStrategy").value, c.params)} ${tag}</td>
      <td>${c.signals}</td>
      <td><b>${c.win_rate}</b></td><td>${c.win_rate2}</td>
      <td class="${c.avg_ret >= 0 ? "up" : "down"}">${c.avg_ret >= 0 ? "+" : ""}${c.avg_ret}</td>
      <td>${c.median_ret}</td><td>${c.avg_max_gain}</td><td class="down">${c.avg_max_dd}</td>
      <td>${pf}</td>
      <td><span class="${c.stable ? "tag-ok" : "tag-dim"}">${c.segs.join(" / ")}</span></td>
      <td><button class="btn mini">采用</button></td>`;
    tr.querySelector("button").addEventListener("click", (e) => {
      e.stopPropagation();
      applyBtParams($("btStrategy").value, c.params);
    });
    tbody.appendChild(tr);
  });
}

function applyBtParams(stratId, params) {
  const card = document.querySelector(`.strat[data-id="${stratId}"]`);
  if (!card) return;
  const pbox = card.querySelector(".strat-params");
  for (const p of STRATS.find(s => s.id === stratId).params) {
    const inp = pbox.querySelector(`[data-k="${p.key}"]`);
    if (!inp || params[p.key] === undefined) continue;
    if (p.type === "bool") inp.checked = !!params[p.key];
    else inp.value = params[p.key];
  }
  let item = state.chain.find(c => c.id === stratId);
  if (!item) {
    addToChain(stratId);
    item = state.chain.find(c => c.id === stratId);
  }
  item.params = { ...params };
  syncCheckboxes();
  renderChain();
  toast(`已采用「${stratName(stratId)}」回测最优参数，可直接点击「开始选股」`);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

$("btnBacktest").addEventListener("click", runBacktest);
$("btStableOnly").addEventListener("change", () => { if (btLastResult) renderBtResults(); });

/* ---------------- 数据同步与状态 ---------------- */
let pollTimer = null;

async function refreshMeta() {
  try {
    const m = await api("/api/meta");
    const parts = [`数据更新至 <b>${m.last_trade_date || "—"}</b>`, `股票 ${m.stock_count} 只`,
      `库 ${m.db_size_mb}MB`];
    if (m.last_sync_ts) parts.push(`上次同步 ${m.last_sync_ts}`);
    $("metaText").innerHTML = parts.join(" · ");
  } catch (e) { /* ignore */ }
}

function setSyncUI(st) {
  const running = st.status === "running";
  $("btnSyncInc").disabled = running;
  $("btnSyncFull").disabled = running;
  $("syncBar").classList.toggle("hidden", !running);
  if (!running) {
    if (st.status === "done") { toast(`数据更新完成：${st.message}`); refreshMeta(); }
    if (st.status === "error") toast("数据更新失败：" + st.error, true);
    return;
  }
  const pct = st.total ? Math.round(st.done / st.total * 100) : 0;
  $("syncMsg").textContent = `${st.phase} · ${st.current || ""} · ${st.message || ""}`;
  $("syncPct").textContent = `${st.done}/${st.total} (${pct}%)`;
  $("syncFill").style.width = pct + "%";
}

async function startSync(full) {
  try {
    const st = await post("/api/sync", { full });
    setSyncUI(st);
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = setInterval(async () => {
      try { setSyncUI(await api("/api/sync/status")); }
      catch (e) { /* ignore */ }
    }, 1000);
  } catch (e) { toast("无法启动同步：" + e.message, true); }
}

$("btnSyncInc").addEventListener("click", () => startSync(false));
$("btnSyncFull").addEventListener("click", () => startSync(true));
$("btnRun").addEventListener("click", runScreen);

/* ---------------- 主线雷达（见龙在田） ---------------- */
let rdData = null;

function switchPane(pane) {
  document.querySelectorAll(".tab").forEach(x => x.classList.toggle("on", x.dataset.pane === pane));
  for (const id of ["paneScreener", "paneRadar"]) {
    $(id).classList.toggle("hidden", id !== pane);
  }
}
document.querySelectorAll(".tab").forEach(t => t.addEventListener("click", () => switchPane(t.dataset.pane)));

const shortList = (txt) => {
  const parts = String(txt).split("、");
  return parts.length > 1 ? `${parts[0]} +${parts.length - 1}` : txt;
};

const gradeCls = (g) => ({ "主线确认": "g1", "主线候选": "g2", "观察": "g3", "放弃": "g4" })[g] || "g4";

async function runRadar(kind) {
  const btn = kind === "verify" ? $("btnRadarVerify") : $("btnRadar");
  const other = kind === "verify" ? $("btnRadar") : $("btnRadarVerify");
  const label = btn.textContent;
  btn.disabled = true; other.disabled = true;
  btn.textContent = "计算中…";
  $("rdStats").textContent = "计算中（首次需加载数据库，约 10 秒）…";
  try {
    const q = new URLSearchParams({
      msg: $("rdMsg").value,
      corr: $("rdCorr").value || "0.65",
      top: $("rdTop").value || "8",
    });
    if (kind !== "verify" && $("rdDate").value) q.set("date", $("rdDate").value);
    const data = await api("/api/radar" + (kind === "verify" ? "/verify" : "") + "?" + q);
    rdData = data;
    renderRadar(data, kind === "verify");
    if (!data.rows.length) toast("今日没有成团的题材（涨幅≥5%的个股不足或相关性不达标）");
  } catch (e) {
    toast("主线雷达失败：" + e.message, true);
    $("rdStats").textContent = "";
  } finally {
    btn.disabled = false; other.disabled = false;
    btn.textContent = label;
  }
}

function renderRadar(data, isVerify) {
  const tbody = document.querySelector("#rdTable tbody");
  tbody.innerHTML = "";
  $("rdEmpty").classList.toggle("hidden", data.rows.length > 0);
  $("rdDetail").innerHTML = "";
  const prefix = isVerify ? `验证 ${data.prev_date} → ${data.date}` : `交易日 ${data.date}`;
  $("rdStats").textContent =
    `${prefix} · 消息 ${data.msg} · 成团 ${data.themes} 个${data.quotes ? "" : "（未取市值，按成交额估算中军）"}`;
  data.rows.forEach((r, i) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${i + 1}</td>
      <td>${r.theme}</td>
      <td><b>${r.score}</b></td>
      <td><span class="lg ${gradeCls(r.grade)}">${r.grade}</span></td>
      <td>${r.lu}</td><td>${r.fb}</td><td>${r.streak}</td>
      <td class="${r.idx_pct >= 0 ? "up" : "down"}">${r.idx_pct >= 0 ? "+" : ""}${fmt(r.idx_pct)}</td>
      <td>${fmt(r.volr)}</td>
      <td>${r.breakout ? '<span class="tag-ok">是</span>' : "否"}</td>
      <td title="${r.mid}">${shortList(r.mid)}</td><td>${r.old}</td>
      <td>${r.pass !== undefined ? r.pass + "/3" : ""}</td>`;
    tr.addEventListener("click", () => {
      tbody.querySelectorAll("tr").forEach(x => x.classList.remove("sel"));
      tr.classList.add("sel");
      renderRadarDetail(r);
    });
    tbody.appendChild(tr);
  });
  renderVerdict(data, isVerify);
  // 扫描完自动展开第一名，直接看到它为什么是这个分
  const first = tbody.querySelector("tr");
  if (first) { first.classList.add("sel"); renderRadarDetail(data.rows[0]); }
}

function passCount(v) {
  return (v.premium >= 3 ? 1 : 0) + (v.keep >= 40 ? 1 : 0) + (v.mid_ok ? 1 : 0);
}

function verdictOf(r, isVerify) {
  if (!isVerify) {
    if (r.score >= 80) return ["g1", "主线确认：今天就可拿中军打底，明天竞价 3/3 再加满"];
    if (r.score >= 65) return ["g2", "明天 9:15 竞价验证：3/3 上仓位、2/3 试仓 2~3 成、≤1/3 放弃"];
    if (r.score >= 50) return ["g3", "只做最强那一只的隔日溢价，不加仓、不持股过周末"];
    return ["g4", "不成型，空仓等下一个"];
  }
  const p = r.pass || 0;
  if (r.score < 50) return ["g4", `昨日只有 ${r.score} 分，本就不成型；验证再强也不追，只观察`];
  if (r.score >= 65 && p >= 3) return ["g1", "3/3 通过 + 昨日是候选：上仓位 6~8 成（中军打底、龙头进攻）"];
  if (p >= 3) return ["g2", "3/3 通过，但昨日只是观察：试仓 3 成，别重仓"];
  if (p === 2) return ["g2", "2/3 通过：试仓 2~3 成，回踩确认再加"];
  if (p === 1) return ["g4", "1/3 通过：降级为轮动，只做超短 ≤1 成"];
  return ["g4", "0/3：昨天就是一日游，放弃"];
}

function renderVerdict(data, isVerify) {
  const box = $("rdVerdict");
  if (!data.rows.length) { box.classList.add("hidden"); return; }
  const r = data.rows[0];
  const [cls, action] = verdictOf(r, isVerify);
  const title = isVerify ? `昨日第一题材：${r.theme}` : `今日第一题材：${r.theme}`;
  let extra = "";
  if (isVerify) {
    extra = "其他题材：" + data.rows.slice(1).map(x => {
      const p = passCount(x.verify || {});
      return `${x.theme.split(" 等")[0]} ${x.score}分 ${p}/3`;
    }).join(" ｜ ");
  } else {
    extra = `盯这三只：空间龙 <b>${r.space}</b> ｜ 中军 ${r.mid} ｜ 老龙 ${r.old}`;
  }
  box.innerHTML = `<b>结论：</b>${title} <span class="lg ${cls}">${r.grade} ${r.score}</span>
    → <span class="v-action">${action}</span>
    <div class="v-focus">${extra}</div>`;
  box.classList.remove("hidden");
}

function renderRadarDetail(r) {
  const p = r.parts || {};
  const base0 = `消息${p.消息}+首日${p.首日}+中军${p.中军}+老龙${p.老龙}=${p.初评}/85`;
  const partTxt = p.验证 === null || p.验证 === undefined
    ? `初评 ${base0}，折算 ${r.score} 分`
    : `昨日 ${base0}（${r.score}分）｜ 今日验证 +${p.验证}，合计 ${r.score_after}/100`;
  let verifyTxt = "";
  if (r.verify) {
    verifyTxt = ` ｜ 竞价 ${r.verify.premium >= 0 ? "+" : ""}${fmt(r.verify.premium)}% · 首板留存 ${r.verify.keep}% · 中军${r.verify.mid_ok ? "稳" : "弱"}`;
  }
  const chips = r.members.map(m => {
    const tags = [];
    if (m.streak > 1) tags.push(`${m.streak}连板`);
    else if (m.limit) tags.push("涨停");
    else if (m.first) tags.push("首板");
    if (m.cap !== null && m.cap >= 100) tags.push(`中军${m.cap.toFixed(0)}亿`);
    const cls = m.limit ? "limit" : (m.cap !== null && m.cap >= 100 ? "mid" : "");
    return `<span class="mchip ${cls}">${m.name} ${m.pct >= 0 ? "+" : ""}${fmt(m.pct, 1)}%${tags.length ? " · " + tags.join("·") : ""}</span>`;
  }).join("");
  $("rdDetail").innerHTML = `
    <div class="rd-detail">
      <div class="rd-dhead">
        <b>${r.theme}</b>
        <span class="lg ${gradeCls(r.grade)}">${r.grade} ${r.score}</span>
        <span>空间龙 ${r.space} ｜ ${partTxt}${verifyTxt}</span>
      </div>
      <div class="rd-members">${chips}</div>
    </div>`;
}

$("btnRadar").addEventListener("click", () => runRadar("scan"));
$("btnRadarVerify").addEventListener("click", () => runRadar("verify"));

/* ---------------- 启动 ---------------- */
(function initTabFromUrl() {
  const q = new URLSearchParams(location.search);
  if (q.get("tab") === "radar") {
    switchPane("paneRadar");
    const run = q.get("run");
    if (run) setTimeout(() => runRadar(run === "verify" ? "verify" : "scan"), 50);
  }
})();

(async function init() {
  try {
    const data = await api("/api/strategies");
    STRATS = data.strategies;
    renderLibrary();
    initBacktest();
  } catch (e) { toast("策略加载失败：" + e.message, true); }
  await refreshMeta();
  try {
    const st = await api("/api/sync/status");
    setSyncUI(st);
    if (st.status === "running") {
      pollTimer = setInterval(async () => setSyncUI(await api("/api/sync/status")), 1000);
    }
  } catch (e) { /* ignore */ }
})();
