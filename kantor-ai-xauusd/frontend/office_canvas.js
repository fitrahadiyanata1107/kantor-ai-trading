(() => {
  "use strict";

  const params = new URLSearchParams(window.location.search);
  if (params.get("embed") === "android") {
    document.body.classList.add("embed-android");
  }

  const canvas = document.getElementById("officeCanvas");
  const ctx = canvas.getContext("2d");

  const elClock = document.getElementById("wibClock");
  const elDate = document.getElementById("wibDate");
  const elMode = document.getElementById("modeBadge");
  const elSession = document.getElementById("sessionBadge");
  const elFocusPill = document.getElementById("focusPill");
  const elSpread = document.getElementById("spreadChip");
  const elNews = document.getElementById("newsChip");
  const elAi = document.getElementById("aiChip");
  const elWsStatus = document.getElementById("wsStatusText");
  const elAllBoss = document.getElementById("allBossSummary");

  let pinnedRoom = null;
  let latestState = {
    rooms: [
      {
        id: "XAUUSD",
        accent: "#10f5a0",
        price: 3692.5,
        prev_price: 3692.5,
        spread: 0.2,
        bias_m15: "BULLISH",
        zone: { type: "BUY", low: 3686.5, high: 3691.0, pips_away: 1.5 },
        plan: { entry: 3688.75, sl: 3684.0, tp: 3698.25, sl_pips: 47.5, tp_pips: 95.0, rr: "1:2" },
        target_headline: "XAUUSD: Menunggu zona buy 3686.50-3691.00",
        m15_candles: [],
        checklist: [],
        active_speaker: "ANALIS",
        agents: {
          ANALIS: { id: "ANALIS", name: "Analis XAUUSD", speech: "Memuat analisa M15 & M5 XAUUSD..." },
          BOS: { status: "Standby" },
        },
      },
      {
        id: "BTCUSD",
        accent: "#fbbf24",
        price: 46800.0,
        prev_price: 46800.0,
        spread: 6.4,
        bias_m15: "BULLISH",
        zone: { type: "BUY", low: 46560.0, high: 46740.0, pips_away: 60.0 },
        plan: { entry: 46650.0, sl: 46475.0, tp: 47000.0, sl_pips: 175.0, tp_pips: 350.0, rr: "1:2" },
        target_headline: "BTCUSD: Menunggu zona",
        m15_candles: [],
        checklist: [],
        active_speaker: "PEMBURU",
        agents: { ANALIS: { name: "Analis BTCUSD", speech: "" }, BOS: { status: "Standby" } },
      },
      {
        id: "USOIL",
        accent: "#38bdf8",
        price: 77.65,
        prev_price: 77.65,
        spread: 0.02,
        bias_m15: "BULLISH",
        zone: { type: "BUY", low: 77.0, high: 77.45, pips_away: 20.0 },
        plan: { entry: 77.22, sl: 76.75, tp: 78.16, sl_pips: 47.0, tp_pips: 94.0, rr: "1:2" },
        target_headline: "USOIL: Menunggu zona",
        m15_candles: [],
        checklist: [],
        active_speaker: "SATPAM",
        agents: { ANALIS: { name: "Analis USOIL", speech: "" }, BOS: { status: "Standby" } },
      },
    ],
    focused_room: "XAUUSD",
    news: { safe: true },
    meta: { mt5_connected: false, gemini_enabled: false },
  };

  document.querySelectorAll(".ticker-card").forEach((card) => {
    card.addEventListener("click", () => {
      const id = card.getAttribute("data-room");
      pinnedRoom = pinnedRoom === id ? null : id;
      renderHud();
    });
  });

  const VW = 840;
  const VH = 860;

  function resizeCanvas() {
    const rect = canvas.parentElement.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.max(300, Math.floor(rect.width * dpr));
    canvas.height = Math.max(300, Math.floor(rect.height * dpr));
  }
  window.addEventListener("resize", resizeCanvas);
  resizeCanvas();

  function iso(gx, gy, gz = 0) {
    return {
      x: VW * 0.5 + (gx - gy) * 39,
      y: VH * 0.65 + (gx + gy) * 20.5 - gz * 30,
    };
  }

  function updateClock() {
    const now = new Date();
    const timeFmt = new Intl.DateTimeFormat("id-ID", {
      timeZone: "Asia/Jakarta",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    }).format(now);
    const dateFmt = new Intl.DateTimeFormat("id-ID", {
      timeZone: "Asia/Jakarta",
      weekday: "short",
      day: "2-digit",
      month: "short",
      year: "numeric",
    }).format(now);

    if (elClock) elClock.textContent = `${timeFmt.replace(/\./g, ":")} WIB`;
    if (elDate) elDate.textContent = dateFmt;

    const utcHour = now.getUTCHours();
    let sess = "Sesi: Asia";
    if (utcHour >= 7 && utcHour < 13) sess = "Sesi: London Open";
    else if (utcHour >= 13 && utcHour < 17) sess = "Sesi: London / NY";
    else if (utcHour >= 17 && utcHour < 22) sess = "Sesi: New York";
    if (elSession) elSession.textContent = sess;
  }
  setInterval(updateClock, 1000);
  updateClock();

  function fmtPrice(v) {
    return Number(v ?? 0).toLocaleString("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
  }

  function getFocusedRoom() {
    const rooms = latestState.rooms || [];
    const targetId = pinnedRoom || latestState.focused_room || "XAUUSD";
    return rooms.find((r) => r.id === targetId) || rooms[0];
  }

  function renderHud() {
    const rooms = latestState.rooms || [];
    const meta = latestState.meta || {};
    if (elMode) {
      elMode.textContent = meta.mt5_connected
        ? "MT5 Live • 3 Tim Analis (M5 & M15)"
        : "Mode Simulasi • 3 Tim Analis (M5 & M15)";
    }

    const focused = getFocusedRoom();
    const activeId = focused ? focused.id : "XAUUSD";

    for (const r of rooms) {
      const card = document.querySelector(`.ticker-card[data-room="${r.id}"]`);
      if (card) card.classList.toggle("active", r.id === activeId);

      const elBias = document.getElementById(`tbias-${r.id}`);
      const elPrice = document.getElementById(`tprice-${r.id}`);
      const elScore = document.getElementById(`tscore-${r.id}`);
      const elBoss = document.getElementById(`tboss-${r.id}`);

      if (elBias) {
        elBias.textContent = r.bias_m15 === "BULLISH" ? "BULL" : "BEAR";
        elBias.classList.toggle("bearish", r.bias_m15 === "BEARISH");
      }
      if (elPrice) {
        elPrice.textContent = fmtPrice(r.price);
        elPrice.style.color = r.price >= r.prev_price ? "#a7f3d0" : "#fda4af";
      }
      const done = (r.checklist || []).filter((c) => c.done).length;
      if (elScore) elScore.textContent = `${done}/${(r.checklist || []).length || 6}`;
      if (elBoss) elBoss.textContent = r.agents?.BOS?.status || "Standby";
    }

    const news = latestState.news || {};
    elNews.textContent = news.safe
      ? "News USD: Aman"
      : `News: ${news.upcoming_event || "High Impact"} (${news.minutes_to_event}m)`;
    elNews.style.color = news.safe ? "#a7f3d0" : "#fda4af";
    elAi.textContent = meta.gemini_enabled ? "AI: Gemini Flash" : "AI: SMC Engine";

    if (!focused) return;

    elFocusPill.textContent = pinnedRoom ? `Pin Chart: ${focused.id}` : `Chart & Bubble: ${focused.id}`;
    elSpread.textContent = `Spread ${focused.id}: ${(focused.spread ?? 0.2).toFixed(2)}`;
    if (elAllBoss) {
      elAllBoss.textContent = rooms.map((r) => `${r.id}: ${r.agents?.BOS?.status || "Standby"}`).join(" • ");
    }

    // Render ALL 3 pair columns simultaneously (XAUUSD, BTCUSD, USOIL) without alternating
    const shortLabels = {
      1: "Bias M15 searah",
      2: "Zona M15 siap",
      3: "Sentuh zona",
      4: "Sweep likuiditas",
      5: "News USD aman",
      6: "MSS M5 entry",
    };

    for (const r of rooms) {
      const colEl = document.getElementById(`col-${r.id}`);
      if (!colEl) continue;

      const pips = r.zone?.pips_away ?? 0;
      const pipsText = pips <= 0 ? "Zona" : `${pips.toFixed(1)}p`;
      const dir = (r.zone?.type || "BUY").toLowerCase();
      const zoneRange = `${fmtPrice(r.zone?.low ?? 0)}-${fmtPrice(r.zone?.high ?? 0)}`;
      const plan = r.plan || {};

      const checksHtml = (r.checklist || [])
        .map((c) => {
          const doneCls = c.done ? " done" : "";
          const ico = c.done ? "✓" : "•";
          const txt = shortLabels[c.id] || c.label;
          const shortTag = c.agent === "PEMBURU" ? "PMB" : c.agent === "SATPAM" ? "STP" : c.agent === "ANALIS" ? "ANL" : "BOS";
          return (
            `<li class="pc-chk${doneCls}">` +
              `<span class="pc-chk-l"><span class="pc-ico">${ico}</span><span class="pc-lbl">${txt}</span></span>` +
              `<span class="pc-tag tag-${c.agent}">${shortTag}</span>` +
            `</li>`
          );
        })
        .join("");

      colEl.innerHTML =
        `<div class="pc-head">` +
          `<span class="pc-title">${r.id} (${r.bias_m15 === "BULLISH" ? "BUY" : "SELL"})</span>` +
          `<span class="pc-pips">${pipsText}</span>` +
        `</div>` +
        `<div class="pc-zone">${dir}: ${zoneRange}</div>` +
        `<div class="pc-plan">` +
          `<div class="pc-cell en"><span class="pc-k">Entry</span><span class="pc-v">${fmtPrice(plan.entry)}</span></div>` +
          `<div class="pc-cell sl"><span class="pc-k">SL</span><span class="pc-v">${fmtPrice(plan.sl)}</span></div>` +
          `<div class="pc-cell tp"><span class="pc-k">TP</span><span class="pc-v">${fmtPrice(plan.tp)}</span></div>` +
        `</div>` +
        `<ul class="pc-checks">${checksHtml}</ul>`;
    }
  }

  function fillPoly(pts, fill, stroke = null, lw = 1.2) {
    ctx.beginPath();
    ctx.moveTo(pts[0].x, pts[0].y);
    for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i].x, pts[i].y);
    ctx.closePath();
    if (fill) {
      ctx.fillStyle = fill;
      ctx.fill();
    }
    if (stroke) {
      ctx.strokeStyle = stroke;
      ctx.lineWidth = lw;
      ctx.stroke();
    }
  }

  function drawIsoBox(gx, gy, gz, w, d, h, topCol, leftCol, rightCol, strokeCol) {
    const p000 = iso(gx, gy, gz);
    const p100 = iso(gx + w, gy, gz);
    const p110 = iso(gx + w, gy + d, gz);
    const p010 = iso(gx, gy + d, gz);
    const p001 = iso(gx, gy, gz + h);
    const p101 = iso(gx + w, gy, gz + h);
    const p111 = iso(gx + w, gy + d, gz + h);
    const p011 = iso(gx, gy + d, gz + h);
    fillPoly([p010, p110, p111, p011], leftCol, strokeCol, 0.9);
    fillPoly([p100, p110, p111, p101], rightCol, strokeCol, 0.9);
    fillPoly([p001, p101, p111, p011], topCol, strokeCol, 0.9);
  }

  // 3 distinct team pods inside ONE unified isometric trading floor
  const TEAM_PODS = [
    {
      id: "XAUUSD",
      label: "TIM XAUUSD",
      accent: "#10f5a0",
      zoneFill: "rgba(16, 245, 160, 0.06)",
      bounds: { x0: -4.1, y0: 0.25, x1: -0.45, y1: 4.15 },
      labelPos: { gx: -2.3, gy: 4.42 },
      members: [
        { role: "ANALIS", short: "A", gx: -3.2, gy: 1.15, shirt: "#0e7490", color: "#38bdf8", phase: 0.2 },
        { role: "PEMBURU", short: "P", gx: -1.35, gy: 1.15, shirt: "#b45309", color: "#fbbf24", phase: 1.1 },
        { role: "SATPAM", short: "S", gx: -3.2, gy: 3.1, shirt: "#047857", color: "#10f5a0", phase: 2.0 },
        { role: "BOS", short: "B", gx: -1.35, gy: 3.1, shirt: "#6d28d9", color: "#c084fc", phase: 2.9 },
      ],
    },
    {
      id: "BTCUSD",
      label: "TIM BTCUSD",
      accent: "#fbbf24",
      zoneFill: "rgba(251, 191, 36, 0.06)",
      bounds: { x0: 0.35, y0: -4.15, x1: 4.25, y1: -0.45 },
      labelPos: { gx: 4.55, gy: -2.3 },
      members: [
        { role: "ANALIS", short: "A", gx: 1.25, gy: -3.25, shirt: "#0e7490", color: "#38bdf8", phase: 0.7 },
        { role: "PEMBURU", short: "P", gx: 3.15, gy: -3.25, shirt: "#b45309", color: "#fbbf24", phase: 1.6 },
        { role: "SATPAM", short: "S", gx: 1.25, gy: -1.35, shirt: "#047857", color: "#10f5a0", phase: 2.5 },
        { role: "BOS", short: "B", gx: 3.15, gy: -1.35, shirt: "#6d28d9", color: "#c084fc", phase: 3.4 },
      ],
    },
    {
      id: "USOIL",
      label: "TIM USOIL",
      accent: "#38bdf8",
      zoneFill: "rgba(56, 189, 248, 0.06)",
      bounds: { x0: 0.35, y0: 0.25, x1: 4.25, y1: 4.15 },
      labelPos: { gx: 2.3, gy: 4.42 },
      members: [
        { role: "ANALIS", short: "A", gx: 1.25, gy: 1.15, shirt: "#0e7490", color: "#38bdf8", phase: 1.0 },
        { role: "PEMBURU", short: "P", gx: 3.15, gy: 1.15, shirt: "#b45309", color: "#fbbf24", phase: 1.9 },
        { role: "SATPAM", short: "S", gx: 1.25, gy: 3.1, shirt: "#047857", color: "#10f5a0", phase: 2.8 },
        { role: "BOS", short: "B", gx: 3.15, gy: 3.1, shirt: "#6d28d9", color: "#c084fc", phase: 3.7 },
      ],
    },
  ];

  function drawUnifiedOffice(focused, t) {
    const accent = focused?.accent || "#10f5a0";

    // Single big trading floor [-4.9 .. 4.9]
    fillPoly(
      [iso(-4.9, -4.9, 0), iso(4.9, -4.9, 0), iso(4.9, 4.9, 0), iso(-4.9, 4.9, 0)],
      "#071310",
      "rgba(148, 226, 200, 0.26)",
      1.5
    );

    // Subtle floor grid
    ctx.strokeStyle = "rgba(148, 226, 200, 0.05)";
    ctx.lineWidth = 1;
    for (let i = -4; i <= 4; i++) {
      const a = iso(i, -4.9, 0);
      const b = iso(i, 4.9, 0);
      ctx.beginPath();
      ctx.moveTo(a.x, a.y);
      ctx.lineTo(b.x, b.y);
      ctx.stroke();
      const c = iso(-4.9, i, 0);
      const d = iso(4.9, i, 0);
      ctx.beginPath();
      ctx.moveTo(c.x, c.y);
      ctx.lineTo(d.x, d.y);
      ctx.stroke();
    }

    // Back walls
    const wallH = 5.1;
    fillPoly([iso(-4.9, -4.9, 0), iso(4.9, -4.9, 0), iso(4.9, -4.9, wallH), iso(-4.9, -4.9, wallH)], "#091815", "rgba(148,226,200,0.18)", 1.2);
    fillPoly([iso(-4.9, -4.9, 0), iso(-4.9, 4.9, 0), iso(-4.9, 4.9, wallH), iso(-4.9, -4.9, wallH)], "#071310", "rgba(148,226,200,0.18)", 1.2);

    // Subtle crown LED strip
    const wl2 = iso(4.9, -4.9, wallH);
    const wl3 = iso(-4.9, -4.9, wallH);
    const wr2 = iso(-4.9, 4.9, wallH);
    ctx.save();
    ctx.strokeStyle = accent;
    ctx.shadowColor = accent;
    ctx.shadowBlur = 8;
    ctx.lineWidth = 1.8;
    ctx.beginPath();
    ctx.moveTo(wr2.x, wr2.y);
    ctx.lineTo(wl3.x, wl3.y);
    ctx.lineTo(wl2.x, wl2.y);
    ctx.stroke();
    ctx.restore();

    // Draw the 3 team floor zones inside the 1 room + animated data lines to back-left core hub
    const hubPos = iso(-2.4, -2.4, 0.02);
    TEAM_PODS.forEach((pod, idx) => {
      const isFocusedPod = focused?.id === pod.id;
      const b = pod.bounds;
      const p0 = iso(b.x0, b.y0, 0.01);
      const p1 = iso(b.x1, b.y0, 0.01);
      const p2 = iso(b.x1, b.y1, 0.01);
      const p3 = iso(b.x0, b.y1, 0.01);
      fillPoly([p0, p1, p2, p3], pod.zoneFill, pod.accent, isFocusedPod ? 2.0 : 0.9);

      // Pod nameplate on floor
      const lp = iso(pod.labelPos.gx, pod.labelPos.gy, 0.02);
      ctx.save();
      ctx.font = "500 10.5px Consolas, monospace";
      const tw = ctx.measureText(pod.label).width + 14;
      ctx.fillStyle = "rgba(4, 13, 10, 0.9)";
      ctx.strokeStyle = pod.accent;
      ctx.lineWidth = isFocusedPod ? 1.4 : 0.8;
      ctx.beginPath();
      ctx.roundRect(lp.x - tw / 2, lp.y - 8, tw, 16, 4);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = isFocusedPod ? pod.accent : "#cbd5e1";
      ctx.textAlign = "center";
      ctx.fillText(pod.label, lp.x, lp.y + 3);
      ctx.restore();

      // Data stream from pod center to central FHFX server hub
      const podCenter = iso((b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2, 0.02);
      ctx.strokeStyle = "rgba(148, 226, 200, 0.14)";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(podCenter.x, podCenter.y);
      ctx.lineTo(hubPos.x, hubPos.y);
      ctx.stroke();

      const u = (t * 0.45 + idx * 0.33) % 1;
      ctx.fillStyle = pod.accent;
      ctx.beginPath();
      ctx.arc(podCenter.x + (hubPos.x - podCenter.x) * u, podCenter.y + (hubPos.y - podCenter.y) * u, 2.4, 0, Math.PI * 2);
      ctx.fill();
    });

    // Back-Center FHFX Server & AI Core Hub (between left & right wall screens)
    drawIsoBox(-3.0, -3.0, 0, 1.15, 1.15, 1.5, "#132a24", "#0b1a16", "#0f221d", "rgba(148,226,200,0.34)");
    for (let led = 0; led < 4; led++) {
      const lp = iso(-1.82, -2.75 + led * 0.2, 1.05 - led * 0.16);
      ctx.fillStyle = ((Math.floor(t * 5) + led) % 2 === 0) ? "#10f5a0" : "#38bdf8";
      ctx.fillRect(lp.x - 2, lp.y, 4, 2.5);
    }

    // Left corner plant + Right edge lounge
    drawIsoBox(-4.6, 3.8, 0, 0.55, 0.55, 0.4, "#18352d", "#0e201b", "#132a23", "rgba(16,245,160,0.28)");
    const leaf = iso(-4.32, 4.08, 0.68);
    ctx.fillStyle = "#10b981";
    ctx.beginPath();
    ctx.arc(leaf.x, leaf.y, 10, 0, Math.PI * 2);
    ctx.fill();

    drawLeftChartWall(focused, t, accent);
    drawRightMultiTickerWall(focused, accent);
  }

  function drawLeftChartWall(room, t, accent) {
    const pTL = iso(-4.85, 3.5, 4.5);
    const pTR = iso(-4.85, -3.5, 4.5);
    const pBR = iso(-4.85, -3.5, 1.2);
    const pBL = iso(-4.85, 3.5, 1.2);
    fillPoly([pTL, pTR, pBR, pBL], "#040c0a", accent, 1.5);

    ctx.save();
    ctx.beginPath();
    ctx.moveTo(pTL.x, pTL.y);
    ctx.lineTo(pTR.x, pTR.y);
    ctx.lineTo(pBR.x, pBR.y);
    ctx.lineTo(pBL.x, pBL.y);
    ctx.closePath();
    ctx.clip();

    const ux = pTR.x - pTL.x;
    const uy = pTR.y - pTL.y;
    const vx = pBL.x - pTL.x;
    const vy = pBL.y - pTL.y;
    const wallPt = (u, v) => ({ x: pTL.x + ux * u + vx * v, y: pTL.y + uy * u + vy * v });

    const hdr = wallPt(0.06, 0.15);
    ctx.save();
    ctx.translate(hdr.x, hdr.y);
    ctx.transform(1, uy / ux, 0, 1, 0, 0);
    ctx.fillStyle = "#94a3b8";
    ctx.font = "500 10px Consolas, monospace";
    ctx.fillText(`${room?.id || "XAUUSD"} • M15 & M5`, 0, 0);
    ctx.restore();

    const candles = room?.m15_candles && room.m15_candles.length > 2
      ? room.m15_candles
      : [{ o: 100, h: 102, l: 99, c: 101 }, { o: 101, h: 103, l: 100, c: 102 }];
    const zLow = room?.zone?.low ?? candles[0].l;
    const zHigh = room?.zone?.high ?? candles[0].h;
    const minP = Math.min(...candles.map((c) => c.l), zLow) - 0.5;
    const maxP = Math.max(...candles.map((c) => c.h), zHigh, minP + 1) + 0.5;
    const toV = (p) => 0.88 - ((p - minP) / (maxP - minP)) * 0.65;

    fillPoly([wallPt(0.05, toV(zHigh)), wallPt(0.95, toV(zHigh)), wallPt(0.95, toV(zLow)), wallPt(0.05, toV(zLow))], "rgba(16, 245, 160, 0.16)", "rgba(16, 245, 160, 0.35)", 1);

    candles.forEach((c, idx) => {
      const u = 0.08 + (idx / Math.max(1, candles.length - 1)) * 0.84;
      const col = c.c >= c.o ? "#10f5a0" : "#fb7185";
      const wt = wallPt(u, toV(c.h));
      const wb = wallPt(u, toV(c.l));
      ctx.strokeStyle = col;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(wt.x, wt.y);
      ctx.lineTo(wb.x, wb.y);
      ctx.stroke();

      const bt = toV(Math.max(c.o, c.c));
      const bb = Math.max(bt + 0.02, toV(Math.min(c.o, c.c)));
      fillPoly([wallPt(u - 0.012, bt), wallPt(u + 0.012, bt), wallPt(u + 0.012, bb), wallPt(u - 0.012, bb)], col, null);
    });

    const pV = toV(room?.price ?? candles[candles.length - 1].c);
    const lp1 = wallPt(0.05, pV);
    const lp2 = wallPt(0.94, pV);
    ctx.setLineDash([4, 3]);
    ctx.strokeStyle = "#fde047";
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(lp1.x, lp1.y);
    ctx.lineTo(lp2.x, lp2.y);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = "#fde047";
    ctx.beginPath();
    ctx.arc(lp2.x, lp2.y, 2.5 + Math.sin(t * 5) * 0.7, 0, Math.PI * 2);
    ctx.fill();

    ctx.restore();
  }

  function drawRightMultiTickerWall(focused, accent) {
    const pTL = iso(-3.5, -4.85, 4.5);
    const pTR = iso(3.8, -4.85, 4.5);
    const pBR = iso(3.8, -4.85, 1.35);
    const pBL = iso(-3.5, -4.85, 1.35);
    fillPoly([pTL, pTR, pBR, pBL], "#040c0a", accent, 1.5);

    ctx.save();
    ctx.translate((pTL.x + pTR.x) / 2, (pTL.y + pBR.y) / 2);
    ctx.transform(1, (pTR.y - pTL.y) / (pTR.x - pTL.x), 0, 1, 0, 0);

    ctx.textAlign = "center";
    ctx.fillStyle = "#94a3b8";
    ctx.font = "500 10.5px Consolas, monospace";
    ctx.fillText(`FHFX • FOKUS ${focused?.id || "XAUUSD"}`, 0, -28);

    ctx.fillStyle = accent;
    ctx.font = "500 28px Consolas, monospace";
    ctx.fillText(fmtPrice(focused?.price ?? 0), 0, 4);

    const bias = focused?.bias_m15 || "BULLISH";
    const biasCol = bias === "BULLISH" ? "#10f5a0" : "#fb7185";
    ctx.fillStyle = bias === "BULLISH" ? "rgba(16,245,160,0.14)" : "rgba(251,113,133,0.14)";
    ctx.strokeStyle = biasCol;
    ctx.lineWidth = 1.1;
    ctx.beginPath();
    ctx.roundRect(-72, 13, 144, 19, 5);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = biasCol;
    ctx.font = "500 10.5px Consolas, monospace";
    ctx.fillText(`Bias M15 ${bias}`, 0, 26);
    ctx.restore();
  }

  function drawTeamMember(pod, m, isSpeaking, t) {
    // Desk & monitor
    const deskGx = m.gx;
    const deskGy = m.gy - 0.55;
    drawIsoBox(deskGx - 0.44, deskGy - 0.28, 0, 0.88, 0.56, 0.58, "#152b24", "#0c1b16", "#10231d", "rgba(148,226,200,0.22)");
    drawIsoBox(deskGx - 0.24, deskGy - 0.2, 0.58, 0.48, 0.1, 0.38, "#1c362e", "#0b1914", "#122821", m.color);

    const pos = iso(m.gx, m.gy, 0.18);
    if (isSpeaking) {
      ctx.save();
      const pulse = 1 + Math.sin(t * 5) * 0.08;
      ctx.strokeStyle = m.color;
      ctx.shadowColor = m.color;
      ctx.shadowBlur = 10;
      ctx.lineWidth = 1.8;
      ctx.beginPath();
      ctx.ellipse(pos.x, pos.y + 4, 17 * pulse, 8.5 * pulse, 0, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }

    const bob = Math.sin(t * 7 + m.phase) * 1.3;
    const px = Math.round(pos.x);
    const py = Math.round(pos.y - bob);

    // Shadow + compact crisp pixel agent
    ctx.fillStyle = "rgba(0,0,0,0.4)";
    ctx.beginPath();
    ctx.ellipse(pos.x, pos.y + 4, 11, 5.5, 0, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = m.shirt;
    ctx.fillRect(px - 7, py - 18, 14, 14);
    ctx.fillStyle = m.color;
    ctx.fillRect(px - 2, py - 17, 4, 7);

    ctx.fillStyle = "#f4cba4";
    ctx.fillRect(px - 6, py - 29, 12, 11);
    ctx.fillStyle = "#1e293b";
    ctx.fillRect(px - 7, py - 32, 14, 4);
    ctx.fillStyle = m.color;
    ctx.fillRect(px - 5, py - 26, 10, 2.5);

    ctx.save();
    ctx.font = "500 8.5px Consolas, monospace";
    ctx.textAlign = "center";
    ctx.fillStyle = isSpeaking ? "#ffffff" : "#94a3b8";
    ctx.fillText(m.short, px, py + 13);
    ctx.restore();

    return { x: px, y: py - 35, role: m.role, color: m.color, pod };
  }

  function drawAgentSpeechBubble(anchor, agentName, text, color, t) {
    if (!anchor || !text) return;

    ctx.save();
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";
    ctx.font = "400 22px 'Inter', 'Segoe UI', sans-serif";

    const maxTextW = VW - 76;
    const words = text.split(" ");
    const lines = [];
    let curr = "";
    for (const w of words) {
      const test = curr ? `${curr} ${w}` : w;
      if (ctx.measureText(test).width > maxTextW && curr) {
        lines.push(curr);
        curr = w;
      } else {
        curr = test;
      }
    }
    if (curr) lines.push(curr);

    const lineH = 29;
    const padX = 18;
    const padY = 14;
    const longest = Math.max(...lines.map((l) => ctx.measureText(l).width), 200);
    const boxW = Math.min(VW - 32, longest + padX * 2);
    const boxH = lines.length * lineH + padY * 2 + 24;

    const floatY = Math.sin(t * 2.2) * 2;
    let bx = anchor.x - boxW / 2;
    bx = Math.max(16, Math.min(VW - boxW - 16, bx));
    const by = 34 + floatY;

    const tipX = Math.max(bx + 22, Math.min(bx + boxW - 22, anchor.x));
    ctx.strokeStyle = color;
    ctx.globalAlpha = 0.65;
    ctx.lineWidth = 1.6;
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(tipX, by + boxH + 9);
    ctx.lineTo(anchor.x, anchor.y);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;

    ctx.fillStyle = "rgba(6, 18, 15, 0.95)";
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.8;
    ctx.shadowColor = color;
    ctx.shadowBlur = 14;
    ctx.beginPath();
    ctx.roundRect(bx, by, boxW, boxH, 13);
    ctx.fill();
    ctx.shadowBlur = 0;
    ctx.stroke();

    ctx.fillStyle = "rgba(6, 18, 15, 0.95)";
    ctx.beginPath();
    ctx.moveTo(tipX - 8, by + boxH - 1);
    ctx.lineTo(tipX, by + boxH + 10);
    ctx.lineTo(tipX + 8, by + boxH - 1);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.moveTo(tipX - 8, by + boxH);
    ctx.lineTo(tipX, by + boxH + 10);
    ctx.lineTo(tipX + 8, by + boxH);
    ctx.stroke();

    ctx.fillStyle = color;
    ctx.font = "500 14.5px Consolas, monospace";
    ctx.fillText(`● ${(agentName || anchor.role).toUpperCase()}`, bx + padX, by + padY + 12);

    ctx.fillStyle = "#f8fafc";
    ctx.font = "400 22px 'Inter', 'Segoe UI', sans-serif";
    lines.forEach((line, idx) => {
      ctx.fillText(line, bx + padX, by + padY + 40 + idx * lineH);
    });

    ctx.restore();
  }

  function renderFrame(tsMs) {
    const t = tsMs * 0.001;
    const cw = canvas.width;
    const ch = canvas.height;
    ctx.clearRect(0, 0, cw, ch);

    const focused = getFocusedRoom();
    const roomsById = {};
    (latestState.rooms || []).forEach((r) => { roomsById[r.id] = r; });

    ctx.save();
    const scale = Math.min(cw / VW, ch / VH);
    ctx.translate((cw - VW * scale) / 2, (ch - VH * scale) / 2);
    ctx.scale(scale, scale);

    drawUnifiedOffice(focused, t);

    // Flatten all 12 agents across all 3 teams inside the 1 room & sort by painter's depth (gx + gy)
    const allAgents = [];
    TEAM_PODS.forEach((pod) => {
      const rData = roomsById[pod.id] || {};
      const activeSpk = rData.active_speaker || "ANALIS";
      pod.members.forEach((m) => {
        allAgents.push({ pod, m, activeSpk, isFocusedPod: focused?.id === pod.id });
      });
    });
    allAgents.sort((a, b) => (a.m.gx + a.m.gy) - (b.m.gx + b.m.gy));

    let bubbleAnchor = null;
    allAgents.forEach(({ pod, m, activeSpk, isFocusedPod }) => {
      const isSpk = activeSpk === m.role;
      const anchor = drawTeamMember(pod, m, isSpk && isFocusedPod, t);
      if (isSpk && isFocusedPod) {
        bubbleAnchor = anchor;
      }
    });

    if (bubbleAnchor && focused) {
      const spkObj = focused.agents?.[focused.active_speaker];
      if (spkObj) {
        drawAgentSpeechBubble(bubbleAnchor, spkObj.name, spkObj.speech, bubbleAnchor.color, t);
      }
    }

    ctx.restore();
    requestAnimationFrame(renderFrame);
  }
  requestAnimationFrame(renderFrame);

  async function hydrateInitial() {
    try {
      const resp = await fetch("/api/state");
      if (resp.ok) {
        latestState = await resp.json();
        renderHud();
      }
    } catch (_) {}
  }

  function connectWebSocket() {
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${window.location.host}/ws`);
    ws.onopen = () => {
      elWsStatus.textContent = "WebSocket Live • 3 Tim Aktif";
    };
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data && data.rooms) {
          latestState = data;
          renderHud();
        }
      } catch (err) {
        console.error("WS parse error:", err);
      }
    };
    ws.onclose = () => {
      elWsStatus.textContent = "Menghubungkan ulang...";
      setTimeout(connectWebSocket, 2000);
    };
    ws.onerror = () => ws.close();
  }

  renderHud();
  hydrateInitial();
  connectWebSocket();
})();
