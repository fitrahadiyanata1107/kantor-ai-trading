(function () {
  let state = null;
  let selectedSymbol = "XAUUSD";
  let activeTab = "chart";
  let toastTimer = null;

  const el = (id) => document.getElementById(id);

  function showToast(msg) {
    const t = el("toast");
    t.textContent = msg;
    t.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.add("hidden"), 3000);
  }

  function badgeClass(sig) {
    if (sig === "BUY") return "badge-buy";
    if (sig === "SELL") return "badge-sell";
    return "badge-wait";
  }

  function fmt(val, digits = 2) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "--";
    return Number(val).toLocaleString("en-US", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    });
  }

  function selectSymbol(sym) {
    selectedSymbol = sym;
    document.querySelectorAll(".pair-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.sym === sym);
    });
    if (state && Array.isArray(state.symbols)) {
      renderTickers(state.symbols);
      const found = state.symbols.find((s) => s.symbol === sym) || state.symbols[0];
      if (found) renderSelected(found);
    }
  }

  function renderTickers(symbols) {
    const row = el("tickerRow");
    row.innerHTML = "";
    symbols.forEach((s, idx) => {
      const card = document.createElement("div");
      card.className = "ticker-card" + (idx === 1 ? " ticker-mid" : "") + (s.symbol === selectedSymbol ? " selected" : "");
      const chg = Number(s.change_pct || 0);
      const chgText = `${chg >= 0 ? "+" : ""}${chg.toFixed(2)}%`;
      card.innerHTML = `
        <div class="ticker-top">
          <span class="sym">${s.symbol}</span>
          <span class="badge ${badgeClass(s.signal)}">${s.signal}</span>
        </div>
        <div class="ticker-price mono">${s.status === "OK" ? fmt(s.price, 2) : "--"}</div>
        <div class="ticker-foot">${s.score}/${s.max_score} • ${s.bias} (${chgText})</div>
      `;
      card.addEventListener("click", () => selectSymbol(s.symbol));
      row.appendChild(card);
    });
  }

  function renderSelected(s) {
    el("viewportMeta").textContent = `${s.symbol} • ${s.source_ticker}`;
    el("confTitle").textContent = `CONFLUENCE ${s.symbol} (6/6)`;
    el("confBadge").textContent = `${s.score}/${s.max_score} ${s.signal}`;
    el("confBadge").className = `badge ${badgeClass(s.signal)}`;

    const planBar = el("hudPlanBar");
    if (s.plan) {
      planBar.innerHTML = `
        <span>SIDE: <strong>${s.plan.side}</strong></span>
        <span>SL: <strong class="neg">${fmt(s.plan.sl)}</strong></span>
        <span>TP1: <strong class="pos">${fmt(s.plan.tp1)}</strong></span>
        <span>TP2: <strong class="pos">${fmt(s.plan.tp2)}</strong></span>
      `;
    } else {
      planBar.innerHTML = `<span>SIDE: <strong>--</strong></span>`;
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
    ["M15", "H1", "D1"].forEach((k) => {
      const tf = (s.timeframes || {})[k];
      if (!tf) return;
      const cls = tf.bias === "BULLISH" ? "pos" : tf.bias === "BEARISH" ? "neg" : "muted";
      const box = document.createElement("div");
      box.className = "tf-box";
      box.innerHTML = `
        <div class="muted">${k}</div>
        <div class="${cls}"><strong>${tf.bias}</strong></div>
        <div>RSI ${tf.rsi14 ?? "-"}</div>
        <div>ATR ${tf.atr14 ?? "-"}</div>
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
      ctx.fillStyle = "#94a3b8";
      ctx.font = "14px monospace";
      ctx.fillText("Data candle belum tersedia.", 20, 46);
      return;
    }

    const padL = 10;
    const padR = 72;
    const padT = 16;
    const padB = 20;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    let minP = Infinity;
    let maxP = -Infinity;
    candles.forEach((c) => {
      minP = Math.min(minP, c.l, c.e20, c.e50);
      maxP = Math.max(maxP, c.h, c.e20, c.e50);
    });
    if (s.plan) {
      const span = Math.max(maxP - minP, 1e-6);
      const lastC = candles[candles.length - 1].c;
      if (Math.abs(s.plan.sl - lastC) <= span * 1.4) {
        minP = Math.min(minP, s.plan.sl);
        maxP = Math.max(maxP, s.plan.sl);
      }
      if (Math.abs(s.plan.tp1 - lastC) <= span * 1.4) {
        minP = Math.min(minP, s.plan.tp1);
        maxP = Math.max(maxP, s.plan.tp1);
      }
    }

    const margin = Math.max((maxP - minP) * 0.08, 1e-6);
    minP -= margin;
    maxP += margin;
    const yOf = (p) => padT + ((maxP - p) / (maxP - minP)) * plotH;
    const stepX = plotW / candles.length;

    ctx.strokeStyle = "rgba(16, 185, 129, 0.12)";
    ctx.lineWidth = 1;
    ctx.fillStyle = "#64748b";
    ctx.font = "11px monospace";
    for (let i = 0; i <= 4; i++) {
      const y = padT + (plotH * i) / 4;
      const p = maxP - ((maxP - minP) * i) / 4;
      ctx.beginPath();
      ctx.moveTo(padL, y);
      ctx.lineTo(W - padR, y);
      ctx.stroke();
      ctx.fillText(fmt(p, 2), W - padR + 5, y + 4);
    }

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
        ctx.fillText(label, padL + 4, y - 4);
        ctx.restore();
      };
      drawLevel(s.plan.sl, "#f87171", `SL ${fmt(s.plan.sl)}`);
      drawLevel(s.plan.tp1, "#4ade80", `TP1 ${fmt(s.plan.tp1)}`);
    }

    const bodyW = Math.max(3, stepX * 0.56);
    candles.forEach((c, idx) => {
      const cx = padL + idx * stepX + stepX / 2;
      const color = c.c >= c.o ? "#10b981" : "#ef4444";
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

    const drawEma = (key, color) => {
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      candles.forEach((c, idx) => {
        const x = padL + idx * stepX + stepX / 2;
        const y = yOf(c[key]);
        if (idx === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
    };
    drawEma("e20", "#34d399");
    drawEma("e50", "#fbbf24");
  }

  function renderAgents(agents) {
    const grid = el("agentsGrid");
    grid.innerHTML = "";
    const list = Array.isArray(agents) && agents.length > 0 ? agents : [
      { role: "CIO", status: "STANDBY", note: "Menunggu update workflow..." },
    ];
    list.forEach((a) => {
      const st = String(a.status || "STANDBY").toLowerCase().replace(/[^a-z]/g, "");
      const tile = document.createElement("div");
      tile.className = "agent-tile";
      tile.innerHTML = `
        <div class="agent-top">
          <span class="agent-role">${a.role}</span>
          <span class="agent-status st-${st}">${a.status}</span>
        </div>
        <div class="agent-note">${a.note || ""}</div>
      `;
      grid.appendChild(tile);
    });
  }

  function renderMacro(macro) {
    if (!macro) return;
    const regime = macro.regime || "NEUTRAL";
    el("txtMacroTitle").textContent = `MACRO ANALYST • ${regime} • Sentimen global`;
    el("txtMacroBody").textContent = macro.summary || "";
    const badge = el("macroBadge");
    badge.textContent = regime;
    badge.className = "badge " + (regime === "RISK_ON" ? "badge-buy" : regime === "RISK_OFF" ? "badge-sell" : "badge-wait");

    const strip = el("macroStrip");
    strip.innerHTML = "";
    (macro.indicators || []).forEach((m) => {
      const chg = Number(m.change_pct || 0);
      const chip = document.createElement("div");
      chip.className = "macro-chip";
      chip.innerHTML = `
        <div class="mc-k">${m.key}</div>
        <div class="mc-v">${m.value !== null ? fmt(m.value, 2) : "--"}</div>
        <div class="mc-c ${chg >= 0 ? "pos" : "neg"}">${chg >= 0 ? "+" : ""}${chg.toFixed(2)}%</div>
      `;
      strip.appendChild(chip);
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
        if (!s || s.price === null) return "--";
        return `${s.signal} (${s.score}/6) ${fmt(s.price, 2)}`;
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

  function setTab(tab) {
    activeTab = tab;
    el("tabChart").classList.toggle("active", tab === "chart");
    el("tabAgents").classList.toggle("active", tab === "agents");
    el("viewChart").classList.toggle("hidden", tab !== "chart");
    el("viewAgents").classList.toggle("hidden", tab !== "agents");
  }

  async function loadAll() {
    el("btnRefresh").textContent = "…";
    try {
      const bust = `?t=${Date.now()}`;
      const [stateRes, histRes] = await Promise.all([
        fetch(`./data/market_state.json${bust}`, { cache: "no-store" }),
        fetch(`./data/history.json${bust}`, { cache: "no-store" }),
      ]);
      if (!stateRes.ok) throw new Error(`HTTP ${stateRes.status}`);
      state = await stateRes.json();
      const history = histRes.ok ? await histRes.json() : [];

      el("pillStatus").textContent = state.health === "OK" ? "CLOUD LIVE" : state.health;
      el("txtMeta").textContent = `Cloud 24/7 • Update: ${state.updated_wib || "-"}`;

      const symbols = state.symbols || [];
      renderTickers(symbols);
      const active = symbols.find((x) => x.symbol === selectedSymbol) || symbols[0];
      if (active) renderSelected(active);
      renderAgents(state.agents);
      renderMacro(state.macro);
      renderHistory(history);
    } catch (err) {
      el("pillStatus").textContent = "OFFLINE";
      el("txtMeta").textContent = `Gagal memuat data: ${err.message}`;
    } finally {
      el("btnRefresh").textContent = "↻";
    }
  }

  el("tabChart").addEventListener("click", () => setTab("chart"));
  el("tabAgents").addEventListener("click", () => setTab("agents"));
  el("btnRefresh").addEventListener("click", loadAll);
  el("pillAuto").addEventListener("click", () => {
    showToast("Mode Cloud Monitor (tanpa VPS): AUTO TRADE dinonaktifkan.");
  });

  document.querySelectorAll(".pair-btn").forEach((btn) => {
    btn.addEventListener("click", () => selectSymbol(btn.dataset.sym));
  });

  document.querySelectorAll(".act-btn, .sub-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      showToast(`Tombol ${btn.dataset.action} nonaktif di Cloud Monitor (eksekusi butuh VPS MT5).`);
    });
  });

  loadAll();
})();
