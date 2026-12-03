/* 见龙在田 · 紫气东来 */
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
const post = (url, body) => api(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const fmt = (v, d = 2) => (v === null || v === undefined || Number.isNaN(v)) ? "—" : Number(v).toFixed(d);

function toast(msg, isErr) {
  const t = document.createElement("div");
  t.className = "toast" + (isErr ? " err" : "");
  t.textContent = msg;
  $("toastBox").appendChild(t);
  setTimeout(() => t.remove(), 4200);
}

/* ---------------- 标签页 ---------------- */
let purpleLoaded = false, fbLoaded = false;

function switchPane(pane) {
  document.querySelectorAll(".tab").forEach(x => x.classList.toggle("on", x.dataset.pane === pane));
  for (const id of ["paneDragon", "panePurple"]) $(id).classList.toggle("hidden", id !== pane);
  if (pane === "panePurple" && !purpleLoaded) loadPurple();
  if (pane === "paneDragon" && !fbLoaded) loadFirstBoard();
}
document.querySelectorAll(".tab").forEach(t => t.addEventListener("click", () => switchPane(t.dataset.pane)));

/* ---------------- 见龙在田 · 主线雷达 ---------------- */
let rdData = null;
const shortList = (t) => { const a = String(t).split("、"); return a.length > 1 ? `${a[0]} +${a.length - 1}` : t; };
const gradeCls = (g) => ({ "主线确认": "g1", "主线候选": "g2", "观察": "g3", "放弃": "g4" })[g] || "g4";
const passCount = (v) => (v.premium >= 3 ? 1 : 0) + (v.keep >= 40 ? 1 : 0) + (v.mid_ok ? 1 : 0);

function verdictOf(r, isVerify) {
  if (!isVerify) {
    if (r.score >= 80) return ["g1", "主线确认：今天可拿中军打底，明天竞价 3/3 再加满"];
    if (r.score >= 65) return ["g2", "明天 9:15 竞价验证：3/3 上仓位、2/3 试仓 2~3 成、≤1/3 放弃"];
    if (r.score >= 50) return ["g3", "只做最强那一只的隔日溢价，不加仓、不持股过周末"];
    return ["g4", "不成型，空仓等下一个"];
  }
  const p = r.pass || 0;
  if (r.score < 50) return ["g4", `昨日只有 ${r.score} 分，本就不成型；验证再强也不追`];
  if (r.score >= 65 && p >= 3) return ["g1", "3/3 通过 + 昨日是候选：上仓位 6~8 成（中军打底、龙头进攻）"];
  if (p >= 3) return ["g2", "3/3 通过，但昨日只是观察：试仓 3 成，别重仓"];
  if (p === 2) return ["g2", "2/3 通过：试仓 2~3 成，回踩确认再加"];
  if (p === 1) return ["g4", "1/3 通过：降级为轮动，只做超短 ≤1 成"];
  return ["g4", "0/3：昨天就是一日游，放弃"];
}

async function runRadar(kind) {
  const btn = kind === "verify" ? $("btnRadarVerify") : $("btnRadar");
  const other = kind === "verify" ? $("btnRadar") : $("btnRadarVerify");
  const label = btn.textContent;
  btn.disabled = true; other.disabled = true;
  btn.textContent = "计算中…";
  $("rdStats").textContent = "计算中（首次加载数据库约 10 秒）…";
  try {
    const q = new URLSearchParams({
      msg: $("rdMsg").value,
      corr: $("rdCorr").value || "0.55",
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
  $("rdStats").textContent = `${prefix} · 消息 ${data.msg} · 成团 ${data.themes} 个` +
    (data.quotes ? "" : "（未取市值，按成交额估算中军）");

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
      renderRadarDetail(r, isVerify);
    });
    tbody.appendChild(tr);
  });

  renderVerdict(data, isVerify);
  if (!isVerify) renderMainBoard(data.rows);
  const first = tbody.querySelector("tr");
  if (first) { first.classList.add("sel"); renderRadarDetail(data.rows[0], isVerify); }
}

function renderVerdict(data, isVerify) {
  const box = $("rdVerdict");
  if (!data.rows.length) {
    box.innerHTML = "<b>结论：</b>今天没有主线 —— 空仓等下一个";
    box.classList.remove("hidden");
    return;
  }
  const r = data.rows[0];
  const [cls, action] = verdictOf(r, isVerify);
  const title = isVerify ? `昨日第一题材：${r.theme}` : `今日第一题材：${r.theme}`;
  let extra;
  if (isVerify) {
    extra = data.rows.length > 1
      ? "其他题材：" + data.rows.slice(1).map(x =>
          `${x.theme.split(" 等")[0]} ${x.score}分 ${passCount(x.verify || {})}/3`).join(" ｜ ")
      : "";
  } else {
    extra = `盯这三只：空间龙 <b>${r.space}</b> ｜ 中军 ${r.mid} ｜ 老龙 ${r.old}`;
  }
  box.innerHTML = `<b>结论：</b>${title} <span class="lg ${cls}">${r.grade} ${r.score}</span>
    → <span class="act">${action}</span><div class="sub">${extra}</div>`;
  box.classList.remove("hidden");
}

function renderRadarDetail(r, isVerify) {
  const p = r.parts || {};
  const base0 = `消息${p.消息}+首日${p.首日}+中军${p.中军}+老龙${p.老龙}=${p.初评}/85`;
  const partTxt = p.验证 === null || p.验证 === undefined
    ? `初评 ${base0}，折算 ${r.score} 分`
    : `昨日 ${base0}（${r.score}分）｜ 今日验证 +${p.验证}，合计 ${r.score_after}/100`;
  const chips = (r.members || []).map(m => {
    const tags = [];
    if (m.streak > 1) tags.push(`${m.streak}连板`);
    else if (m.limit) tags.push("涨停");
    else if (m.first) tags.push("首板");
    if (m.cap !== null && m.cap >= 100) tags.push(`中军${m.cap.toFixed(0)}亿`);
    const cls = m.limit ? "limit" : (m.cap !== null && m.cap >= 100 ? "mid" : "");
    return `<span class="mchip ${cls}">${m.name} ${m.pct >= 0 ? "+" : ""}${fmt(m.pct, 1)}%${tags.length ? " · " + tags.join("·") : ""}</span>`;
  }).join("") + ((r.members || []).length > 20 ? `<span class="mchip">… 等 ${r.members.length} 只</span>` : "");
  $("rdDetail").innerHTML = `<div class="detail">
      <b>${r.theme}</b> ｜ 空间龙 ${r.space} ｜ ${partTxt}
      <div class="mchips">${chips}</div></div>`;
}

$("btnRadar").addEventListener("click", () => runRadar("scan"));
$("btnRadarVerify").addEventListener("click", () => runRadar("verify"));

/* ---------------- 主板可买 ---------------- */
const MAIN_BOARD = /^(600|601|603|605|000|001|002|003)/;
const roleOf = (m) => m.streak > 1 ? `${m.streak}连板` : (m.limit ? "涨停" : (m.first ? "首板" : "跟风"));
let mbRows = [];

function gradeCls2(g) { return g === "A" ? "limit" : g === "B" ? "mid" : ""; }

function renderMainBoard(rows) {
  mbRows = rows || [];
  const tbody = document.querySelector("#mbTable tbody");
  const showAll = $("mbAll").checked;
  tbody.innerHTML = "";
  const list = mbRows.slice(0, 8);
  $("mbEmpty").classList.toggle("hidden", list.length > 0);
  for (const r of list) {
    let ms = (r.members || []).filter(m => MAIN_BOARD.test(m.code))
      .sort((a, b) => (b.score || 0) - (a.score || 0));
    const hidden = ms.filter(m => (m.score || 0) < 50).length;
    if (!showAll) ms = ms.filter(m => (m.score || 0) >= 50);
    const chips = ms.slice(0, 6).map(m => {
      const cap = (m.cap !== null && m.cap >= 100) ? `·${m.cap.toFixed(0)}亿` : "";
      return `<span class="mchip ${gradeCls2(m.grade)}"><b>${m.grade}${m.score}</b> ${m.name} ${m.code} ${m.pct >= 0 ? "+" : ""}${fmt(m.pct, 1)}% · ${roleOf(m)}${cap}</span>`;
    }).join("") || '<span class="hint">主板无票 / 全部 D 级 —— 明天放弃这个题材</span>';
    const more = (!showAll && hidden) ? `<span class="hint">（另有 ${hidden} 只 D 级已隐藏）</span>` : "";
    const midPick = ms.filter(m => m.cap !== null && m.cap >= 100).sort((a, b) => b.cap - a.cap)[0];
    tbody.innerHTML += `<tr><td>${r.theme}</td><td><div class="mchips" style="margin:0">${chips}${more}</div></td>
      <td>${midPick ? `<span class="mchip mid">${midPick.name} ${midPick.code}</span>` : "—"}</td></tr>`;
  }
}

$("mbAll").addEventListener("change", () => renderMainBoard(mbRows));

/* ---------------- 首板池 ---------------- */
async function loadFirstBoard() {
  try {
    const d = await api("/api/pool/first_board?limit=40");
    fbLoaded = true;
    $("fbHint").textContent = `交易日 ${d.date} · 涨停中的首板 ${d.total} 只（按成交额排序）`;
    const tbody = document.querySelector("#fbTable tbody");
    tbody.innerHTML = "";
    $("fbEmpty").classList.toggle("hidden", d.rows.length > 0);
    for (const r of d.rows) {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${r.code}</td><td>${r.name}</td>
        <td class="up">+${fmt(r.pct, 1)}</td><td>${fmt(r.amount, 1)}</td>
        <td>${fmt(r.volr)}</td><td>${r.breakout ? "是" : "否"}</td>`;
      tr.addEventListener("click", () => openDrawer(r.code, r.name, `${r.pct >= 0 ? "+" : ""}${fmt(r.pct, 1)}%`));
      tbody.appendChild(tr);
    }
  } catch (e) { toast("首板池加载失败：" + e.message, true); }
}

/* ---------------- 关注池 ---------------- */
async function loadWatch() {
  try {
    const d = await api("/api/watch?key=pcb_small");
    const tbody = document.querySelector("#wtTable tbody");
    tbody.innerHTML = "";
    $("wtEmpty").classList.toggle("hidden", d.rows.length > 0);
    const leader = d.leader ? `${d.leader.name}${d.leader.streak > 1 ? "（" + d.leader.streak + "连板）" : ""}` : "—";
    $("wtHint").textContent = `${d.date} · 涨停 ${d.limit}（昨日 ${d.prev_limit}）｜ 红盘 ${d.up}/${d.n} ｜ 平均 ${d.avg >= 0 ? "+" : ""}${d.avg}% ｜ 龙头 ${leader}` + (d.drop.length ? ` ｜ 掉队 ${d.drop.join("、")}` : "");
    for (const r of d.rows) {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${r.name} <span class="hint">${r.code}</span></td><td>${r.market}</td>
        <td class="${r.pct >= 0 ? "up" : "down"}">${r.pct >= 0 ? "+" : ""}${fmt(r.pct, 1)}</td>
        <td>${r.streak > 1 ? r.streak + "连板" : (r.limit ? "涨停" : "")}</td>
        <td class="${(r.r5 ?? 0) >= 0 ? "up" : "down"}">${fmt(r.r5, 1)}</td>
        <td class="${(r.r20 ?? 0) >= 0 ? "up" : "down"}">${fmt(r.r20, 1)}</td>
        <td>${r.pos === null ? "—" : r.pos + "%"}</td>
        <td>${fmt(r.amount, 1)}</td>`;
      tr.addEventListener("click", () => openDrawer(r.code, r.name, `${r.pct >= 0 ? "+" : ""}${fmt(r.pct, 1)}%`));
      tbody.appendChild(tr);
    }
  } catch (e) { toast("关注池加载失败：" + e.message, true); }
}

/* ---------------- 紫气东来 ---------------- */
const ppCls = { buy: "tg-buy", "blocked": "tg-wait", wait: "tg-wait", sell: "tg-sell", watch: "tg-watch" };

async function loadPurple() {
  try {
    const d = await api("/api/purple");
    purpleLoaded = true;
    const g = d.gate;
    const gtxt = g ? (g.on ? "闸门打开" : "闸门关闭") : "指数数据未取到";
    const gcls = g ? (g.on ? "g1" : "g3") : "g3";
    const b = d.breadth;
    const btxt = b ? `市场宽度 ${b.value}%（阈值 ${b.threshold}%）` : "市场宽度未取到";
    const bcls = b ? (b.on ? "g1" : "g3") : "g3";
    const bon = b ? b.on : false;
    $("ppGate").innerHTML = `<b>大盘闸：</b>${btxt} → <span class="lg ${bcls}">${bon ? "闸门打开" : "闸门关闭"}</span>
      <span class="act">${bon ? "可以做买点信号" : "空仓，所有买点信号一律不做"}</span>
      <div class="sub">参考：中证1000 ${g ? fmt(g.index, 0) : "—"} / 26周线 ${g ? fmt(g.ma26, 0) : "—"}${b && b.date ? " ｜ 宽度数据 " + b.date : ""} ｜ 今日买点 ${d.buy_count} 个、S点 ${d.sell_count} 个</div>`;

    const tbody = document.querySelector("#ppTable tbody");
    tbody.innerHTML = "";
    $("ppEmpty").classList.add("hidden");
    for (const r of d.rows) {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${r.grp}</td><td>${r.name}</td><td>${fmt(r.price)}</td>
        <td>${r.p3}%</td>
        <td title="阈值 ${r.b_pos}">${fmt(r.pos)} <span class="hint">≤${r.b_pos}</span></td>
        <td title="阈值 ${r.b_dry}">${fmt(r.dry)} <span class="hint">≤${r.b_dry}</span></td>
        <td>${fmt(r.ma4)}</td><td>${fmt(r.s_px)}</td>
        <td class="down">${r.stop_px ? fmt(r.stop_px) : "—"}</td>
        <td><span class="lg ${ppCls[r.level] || "g3"}">${r.action}</span></td>`;
      tr.addEventListener("click", () => openDrawer(r.code, r.name, `现价 ${fmt(r.price)}`));
      tbody.appendChild(tr);
    }
  } catch (e) {
    toast("紫气东来加载失败：" + e.message, true);
    $("ppGate").textContent = "加载失败：" + e.message;
  }
}

/* ---------------- K线抽屉 ---------------- */
let chart = null;

async function openDrawer(code, name, sub) {
  $("drawerName").textContent = name;
  $("drawerCode").textContent = `${code} · ${sub || ""}`;
  $("drawerMask").classList.remove("hidden");
  $("drawer").classList.remove("hidden");
  try {
    renderKline(await api(`/api/kline/${code}?days=250`));
  } catch (e) { toast("K线加载失败：" + e.message, true); }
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
  const ups = [];
  data.dates.forEach((d, i) => { if (data.ohlc[i][1] >= data.ohlc[i][0]) ups.push(i); });
  const series = [{
    name: "K线", type: "candlestick", data: data.ohlc,
    itemStyle: { color: "#ef5350", color0: "#26a69a", borderColor: "#ef5350", borderColor0: "#26a69a" },
  }];
  for (const n of [5, 10, 20, 60]) {
    series.push({ name: `MA${n}`, type: "line", data: data.ma[String(n)], smooth: true, showSymbol: false, lineStyle: { width: 1 } });
  }
  series.push({
    name: "成交量", type: "bar", xAxisIndex: 1, yAxisIndex: 1,
    data: data.volume.map((v, i) => ({ value: v, itemStyle: { color: ups.includes(i) ? "#ef5350" : "#26a69a", opacity: .65 } })),
  });
  chart.setOption({
    animation: false, backgroundColor: "transparent",
    tooltip: { trigger: "axis", axisPointer: { type: "cross" } },
    legend: { data: ["K线", "MA5", "MA10", "MA20", "MA60"], textStyle: { color: "#8b97b3" }, top: 0 },
    grid: [{ left: 55, right: 18, top: 34, height: "62%" }, { left: 55, right: 18, top: "78%", height: "14%" }],
    xAxis: [
      { type: "category", data: data.dates, boundaryGap: true, axisLine: { lineStyle: { color: "#26304a" } }, axisLabel: { color: "#8b97b3" } },
      { type: "category", gridIndex: 1, data: data.dates, axisLabel: { show: false }, axisLine: { lineStyle: { color: "#26304a" } } },
    ],
    yAxis: [
      { scale: true, splitLine: { lineStyle: { color: "#1c2438" } }, axisLabel: { color: "#8b97b3" } },
      { gridIndex: 1, splitNumber: 2, axisLabel: { color: "#8b97b3" }, splitLine: { show: false } },
    ],
    dataZoom: [
      { type: "inside", xAxisIndex: [0, 1], start: 40, end: 100 },
      { type: "slider", xAxisIndex: [0, 1], bottom: 0, height: 16, textStyle: { color: "#8b97b3" }, borderColor: "#26304a" },
    ],
    series,
  });
  window.addEventListener("resize", () => chart && chart.resize());
}

$("drawerClose").addEventListener("click", closeDrawer);
$("drawerMask").addEventListener("click", closeDrawer);
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });

/* ---------------- 数据同步 ---------------- */
let pollTimer = null;

async function refreshMeta() {
  try {
    const m = await api("/api/meta");
    const parts = [`数据更新至 <b>${m.last_trade_date || "—"}</b>`, `股票 ${m.stock_count} 只`, `库 ${m.db_size_mb}MB`];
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
    if (st.status === "done") { toast(`数据更新完成：${st.message}`); refreshMeta(); loadFirstBoard(); if (purpleLoaded) loadPurple(); }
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
      try { setSyncUI(await api("/api/sync/status")); } catch (e) { /* ignore */ }
    }, 1000);
  } catch (e) { toast("无法启动同步：" + e.message, true); }
}

$("btnSyncInc").addEventListener("click", () => startSync(false));
$("btnSyncFull").addEventListener("click", () => startSync(true));

/* ---------------- 启动 ---------------- */
(function initTabFromUrl() {
  const q = new URLSearchParams(location.search);
  if (q.get("tab") === "purple") switchPane("panePurple");
  if (q.get("tab") === "radar") switchPane("paneDragon");
  const run = q.get("run");
  if (run) setTimeout(() => runRadar(run === "verify" ? "verify" : "scan"), 50);
})();

(async function init() {
  await refreshMeta();
  loadFirstBoard();
  loadWatch();
  try {
    const st = await api("/api/sync/status");
    setSyncUI(st);
    if (st.status === "running") pollTimer = setInterval(async () => setSyncUI(await api("/api/sync/status")), 1000);
  } catch (e) { /* ignore */ }
})();
