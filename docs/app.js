(function () {
  let currentState = null;
  let selectedSymbol = "XAUUSD";

  const el = (id) => document.getElementById(id);

  function signalClass(sig) {
    if (sig === "BUY") return "pill-buy";
    if (sig === "SELL") return "pill-sell";
    return "pill-wait";
  }

  function formatNum(val, digits = 2) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "-";
    return Number(val).toLocaleString("en-US", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    });
  }

  function renderCards(symbols) {
    const root = el("symbolCards");
    root.innerHTML = "";
    symbols.forEach((s) => {
      const card = document.createElement("div");
      card.className = "card" + (s.symbol === selectedSymbol ? " active" : "");
      const chg = Number(s.change_pct || 0);
      const chgCls = chg >= 0 ? "pos" : "neg";
      const chgText = `${chg >= 0 ? "+" : ""}${chg.toFixed(2)}%`;

      card.innerHTML = `
        <div class="card-top">
          <span class="symbol-name">${s.symbol}</span>
          <span class="pill ${signalClass(s.signal)}">${s.signal}</span>
        </div>
        <div class="card-price">${s.status === "OK" ? formatNum(s.price, 2) : "ERR"}</div>
        <div class="card-chg ${chgCls}">${chgText} vs prev close</div>
        <div class="card-foot">
          <span>${s.score}/${s.max_score} • ${s.bias}</span>
          <span>${s.source_ticker}</span>
        </div>
      `;
      card.addEventListener("click", () => {
        selectedSymbol = s.symbol;
        renderCards(symbols);
        renderDetail(s);
      });
      root.appendChild(card);
    });
  }

  function renderDetail(s) {
    el("chartTitle").textContent = `${s.symbol} — M15 Chart (${s.source_ticker})`;
    el("chartMeta").textContent = `${s.label} • EMA 20 (hijau) • EMA 50 (kuning) • SL/TP level`;
    el("detailScore").textContent = `${s.score}/${s.max_score} ${s.signal}`;
    el("detailScore").className = `pill ${signalClass(s.signal)}`;

    const pills = el("planPills");
    if (s.plan) {
      pills.innerHTML = `
        <span class="plan-chip">SIDE: <strong>${s.plan.side}</strong></span>
        <span class="plan-chip">SL: <strong class="neg">${formatNum(s.plan.sl)}</strong></span>
        <span class="plan-chip">TP1: <strong class="pos">${formatNum(s.plan.tp1)}</strong></span>
        <span class="plan-chip">TP2: <strong class="pos">${formatNum(s.plan.tp2)}</strong></span>
      `;
    } else {
      pills.innerHTML = "";
    }

    const fl = el("factorList");
    fl.innerHTML = "";
    (s.factors || []).forEach((f) => {
      const li = document.createElement("li");
      li.className = "factor-item";
      li.innerHTML = `
        <span>${f.name}</span>
        <strong class="${f.passed ? "pos" : "muted"}">${f.passed ? "PASS" : "WAIT"}</strong>
      `;
      fl.appendChild(li);
    });

    const tfGrid = el("tfGrid");
    tfGrid.innerHTML = "";
    ["M15", "H1", "D1"].forEach((tfKey) => {
      const tf = (s.timeframes || {})[tfKey];
      if (!tf) return;
      const box = document.createElement("div");
      box.className = "tf-box";
      const biasCls = tf.bias === "BULLISH" ? "pos" : tf.bias === "BEARISH" ? "neg" : "muted";
      box.innerHTML = `
        <div class="tf-label">${tfKey}</div>
        <div class="${biasCls}"><strong>${tf.bias}</strong></div>
        <div>RSI: ${tf.rsi14 ?? "-"}</div>
        <div>ATR: ${tf.atr14 ?? "-"}</div>
      `;
      tfGrid.appendChild(box);
    });

    drawChart(s);
  }

  function drawChart(s) {
    const canvas = el("priceChart");
    const ctx = canvas.getContext("2d");
    const W = canvas.width;
    const H = canvas.height;
    ctx.clearRect(0, 0, W, H);

    const candles = s.candles || [];
    if (candles.length < 2) {
      ctx.fillStyle = "#7ea394";
      ctx.font = "14px monospace";
      ctx.fillText("Data candle belum tersedia.", 24, 48);
      return;
    }

    const padL = 12;
    const padR = 74;
    const padT = 18;
    const padB = 22;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    let minP = Infinity;
    let maxP = -Infinity;
    candles.forEach((c) => {
      minP = Math.min(minP, c.l, c.e20, c.e50);
      maxP = Math.max(maxP, c.h, c.e20, c.e50);
    });
    if (s.plan) {
      // Keep chart readable: include SL/TP1 only if reasonably close to current candles
      const span = Math.max(maxP - minP, 1e-6);
      if (Math.abs(s.plan.sl - candles[candles.length - 1].c) <= span * 1.4) {
        minP = Math.min(minP, s.plan.sl);
        maxP = Math.max(maxP, s.plan.sl);
      }
      if (Math.abs(s.plan.tp1 - candles[candles.length - 1].c) <= span * 1.4) {
        minP = Math.min(minP, s.plan.tp1);
        maxP = Math.max(maxP, s.plan.tp1);
      }
    }

    const margin = Math.max((maxP - minP) * 0.08, 1e-6);
    minP -= margin;
    maxP += margin;
    const yOf = (p) => padT + ((maxP - p) / (maxP - minP)) * plotH;
    const stepX = plotW / candles.length;

    // Grid
    ctx.strokeStyle = "rgba(39, 176, 122, 0.12)";
    ctx.lineWidth = 1;
    ctx.fillStyle = "#7ea394";
    ctx.font = "11px monospace";
    for (let i = 0; i <= 4; i++) {
      const y = padT + (plotH * i) / 4;
      const p = maxP - ((maxP - minP) * i) / 4;
      ctx.beginPath();
      ctx.moveTo(padL, y);
      ctx.lineTo(W - padR, y);
      ctx.stroke();
      ctx.fillText(formatNum(p, 2), W - padR + 6, y + 4);
    }

    // Horizontal plan lines
    if (s.plan) {
      const drawLevel = (price, color, label) => {
        if (price < minP || price > maxP) return;
        const y = yOf(price);
        ctx.save();
        ctx.strokeStyle = color;
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.moveTo(padL, y);
        ctx.lineTo(W - padR, y);
        ctx.stroke();
        ctx.fillStyle = color;
        ctx.fillText(`${label}`, padL + 4, y - 4);
        ctx.restore();
      };
      drawLevel(s.plan.sl, "#f87171", `SL ${formatNum(s.plan.sl)}`);
      drawLevel(s.plan.tp1, "#4ade80", `TP1 ${formatNum(s.plan.tp1)}`);
    }

    // Candles
    const bodyW = Math.max(3, stepX * 0.58);
    candles.forEach((c, idx) => {
      const cx = padL + idx * stepX + stepX / 2;
      const bull = c.c >= c.o;
      const color = bull ? "#22c55e" : "#ef4444";
      ctx.strokeStyle = color;
      ctx.fillStyle = color;

      ctx.beginPath();
      ctx.moveTo(cx, yOf(c.h));
      ctx.lineTo(cx, yOf(c.l));
      ctx.stroke();

      const topY = yOf(Math.max(c.o, c.c));
      const botY = yOf(Math.min(c.o, c.c));
      ctx.fillRect(cx - bodyW / 2, topY, bodyW, Math.max(1.5, botY - topY));
    });

    // EMA lines
    const drawLine = (key, color) => {
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      candles.forEach((c, idx) => {
        const x = padL + idx * stepX + stepX / 2;
        const y = yOf(c[key]);
        if (idx === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
    };
    drawLine("e20", "#34d399");
    drawLine("e50", "#f59e0b");
  }

  function renderMacro(macro) {
    if (!macro) return;
    const badge = el("macroRegime");
    badge.textContent = macro.regime || "NEUTRAL";
    badge.className = "pill " + (macro.regime === "RISK_ON" ? "pill-buy" : macro.regime === "RISK_OFF" ? "pill-sell" : "pill-wait");
    el("macroSummary").textContent = macro.summary || "";

    const grid = el("macroGrid");
    grid.innerHTML = "";
    (macro.indicators || []).forEach((m) => {
      const box = document.createElement("div");
      box.className = "macro-box";
      const chg = Number(m.change_pct || 0);
      box.innerHTML = `
        <div class="m-label">${m.key} • ${m.label}</div>
        <div class="m-val">${m.value !== null ? formatNum(m.value, 2) : "-"}</div>
        <div class="small mono ${chg >= 0 ? "pos" : "neg"}">${chg >= 0 ? "+" : ""}${chg.toFixed(2)}%</div>
      `;
      grid.appendChild(box);
    });
  }

  function renderHistory(history) {
    const body = el("historyBody");
    body.innerHTML = "";
    const rows = Array.isArray(history) ? history.slice(0, 12) : [];
    el("historyCount").textContent = `${history.length} entri`;

    rows.forEach((r) => {
      const tr = document.createElement("tr");
      const fmtSym = (sym) => {
        const s = (r.symbols || {})[sym];
        if (!s || s.price === null) return "-";
        return `${s.signal} (${s.score}/6) ${formatNum(s.price, 2)}`;
      };
      tr.innerHTML = `
        <td>${r.updated_wib}</td>
        <td>${r.regime}</td>
        <td>${fmtSym("XAUUSD")}</td>
        <td>${fmtSym("BTCUSD")}</td>
        <td>${fmtSym("USOIL")}</td>
      `;
      body.appendChild(tr);
    });
  }

  async function loadAll() {
    el("refreshBtn").textContent = "...";
    try {
      const bust = `?t=${Date.now()}`;
      const [stateRes, histRes] = await Promise.all([
        fetch(`./data/market_state.json${bust}`, { cache: "no-store" }),
        fetch(`./data/history.json${bust}`, { cache: "no-store" }),
      ]);
      if (!stateRes.ok) throw new Error(`HTTP ${stateRes.status}`);
      const state = await stateRes.json();
      const history = histRes.ok ? await histRes.json() : [];

      currentState = state;
      el("healthBadge").textContent = state.health === "OK" ? "ONLINE 24/7" : state.health;
      el("healthBadge").className = "pill " + (state.health === "OK" ? "pill-live" : "pill-wait");
      el("updatedWib").textContent = state.updated_wib || "-";

      const symbols = state.symbols || [];
      renderCards(symbols);
      const active = symbols.find((x) => x.symbol === selectedSymbol) || symbols[0];
      if (active) renderDetail(active);
      renderMacro(state.macro);
      renderHistory(history);
    } catch (err) {
      el("healthBadge").textContent = "NO DATA";
      el("healthBadge").className = "pill pill-sell";
      el("subtitle").textContent = `Gagal memuat market_state.json: ${err.message}`;
    } finally {
      el("refreshBtn").textContent = "REFRESH";
    }
  }

  el("refreshBtn").addEventListener("click", loadAll);
  loadAll();
})();
