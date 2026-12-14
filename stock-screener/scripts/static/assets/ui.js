/* 使用说明弹窗 + 通用小组件 */
(function(){
  const GUIDE_KEY = "purple_guide_seen_v1";

  const HTML = `
  <div class="pm-mask" id="pmGuide">
    <div class="pm-box" role="dialog" aria-modal="true" aria-label="使用说明">
      <h3>使用说明</h3>
      <div class="pm-sub">Purple AI · 个人量化研究工具</div>

      <h4>🐉 三个模型是什么</h4>
      <ul>
        <li><b>见龙在田</b>：找当天的「主线题材」。先看题材分（≥65 才算有主线），再看里面的主板个股信号。</li>
        <li><b>紫气东来</b>：找「周线低位 + 缩量」的票，做中期埋伏。顶部「宽度」是市场温度，≥55% 才打开。</li>
        <li><b>飞龙在天</b>：连板股观察池。看连板高度、封单、首封时间和板块热度。</li>
      </ul>

      <h4>📊 怎么看数字</h4>
      <ul>
        <li><b>题材分</b>：强度 + 地位 + 容量 + 量能的加权结果，≥80 信号最强，65~79 达标。</li>
        <li><b>延续性</b>：这个题材明天还有没有戏，0~100 分。</li>
        <li><b>宽度</b>：全市场站上 20 日线的股票占比，代表大盘温度。</li>
        <li><b>3/3 验证</b>：次日竞价用三个条件复核昨天的题材，全过才算成立。</li>
      </ul>

      <h4>📈 持仓分析怎么用</h4>
      <ul>
        <li>点右上角 <span class="pm-kbd">🔒 持仓分析</span>，输入口令进入。</li>
        <li>上传券商 App 的「持仓」截图（可多张），10 秒左右自动识别。</li>
        <li><b>务必核对股数和成本</b>，个别行可能需要手动改。</li>
        <li>点「生成看板」，系统给每只票标注所处阶段和指标。</li>
        <li>你的持仓<b>只在你自己的浏览器里计算</b>，不会上传服务器。</li>
      </ul>

      <h4>⏰ 每天什么时候看</h4>
      <ul>
        <li><b>9:15~9:25</b>：看竞价，验证昨天的主线。</li>
        <li><b>15:00 后</b>：看今日复盘，数据会自动更新。</li>
      </ul>

      <div class="pm-tip">
        <b>免责声明</b>：本站为个人量化研究工具，全部内容基于公开历史数据的统计与形态展示，
        <b>仅供学习研究，不构成任何投资建议</b>。不推荐任何证券、不代客理财、不收取任何费用、不承诺任何收益。
        股市有风险，投资需谨慎，据此操作风险自担。
      </div>

      <div class="pm-actions">
        <button class="pm-btn ghost" id="pmClose">知道了</button>
        <button class="pm-btn" id="pmOk">开始使用</button>
      </div>
    </div>
  </div>`;

  function mount(){
    if (document.getElementById("pmGuide")) return;
    const host = document.createElement("div");
    host.innerHTML = HTML;
    document.body.appendChild(host.firstElementChild);

    const mask = document.getElementById("pmGuide");
    const close = () => { mask.classList.remove("on"); localStorage.setItem(GUIDE_KEY, "1"); };
    document.getElementById("pmClose").onclick = close;
    document.getElementById("pmOk").onclick = close;
    mask.addEventListener("click", e => { if (e.target === mask) close(); });
    document.addEventListener("keydown", e => { if (e.key === "Escape") close(); });

    document.querySelectorAll("[data-guide]").forEach(el => el.onclick = () => mask.classList.add("on"));

    if (!localStorage.getItem(GUIDE_KEY)) setTimeout(() => mask.classList.add("on"), 700);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount);
  else mount();
})();
