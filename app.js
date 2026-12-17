const state = {
  overview: null,
  farmers: [],
  activeFarmer: null,
  activeDetail: null,
  language: "en",
  chatHistory: [],
  activeCallId: null,
  lastSpokenText: "",
};

const $ = (id) => document.getElementById(id);

async function api(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

// --- Speech Synthesis (Server gTTS MP3 + Web Speech fallback) ---
async function speakText(text, langCode = state.language) {
  if (!text) return;
  state.lastSpokenText = text;
  const audioEl = $("tts-audio-player");
  try {
    const res = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, language: langCode }),
    });
    if (res.status === 200) {
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      audioEl.src = url;
      await audioEl.play();
      return;
    }
  } catch {
    // Fallback to browser Web Speech API below
  }
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    const meta = state.overview?.languages?.[langCode];
    utter.lang = meta?.bcp47 || "en-IN";
    window.speechSynthesis.speak(utter);
  }
}

// --- Initialization ---
async function init() {
  const overview = await api("/api/overview");
  state.overview = overview;
  renderOverview(overview);
  populateSelectors(overview);
  await loadFarmers();
  await loadPriceForecast();
  await refreshCallLogs();
  addBotMessage(
    "Namaste! I am your Kisan Sahayak Voice Assistant. Ask me about farmer distress risk, irregular rainfall, crop price forecasts, crop damage claims, KCC loans, or say 'Call me' to launch an interactive phone call."
  );
  bindEvents();
}

function renderOverview(ov) {
  const k = ov.kpis;
  $("kpi-total").textContent = k.total_farmers;
  $("kpi-high-crit").textContent = k.high_critical_farmers;
  $("kpi-crit-sub").textContent = `${k.critical_farmers} critical priority`;
  $("kpi-uninsured").textContent = k.uninsured_high_risk;
  $("kpi-damage").textContent = `${k.avg_crop_damage_pct}%`;
  $("kpi-avg-score").textContent = `Avg score: ${k.avg_distress_score}/100`;
  $("kpi-ml-acc").textContent = `${Math.round((ov.model_metrics.distress_level_accuracy || 0) * 100)}%`;
  $("kpi-price-r2").textContent = `Price R²: ${ov.model_metrics.price_r2}`;

  // District weather & distress table
  $("district-tbody").innerHTML = ov.district_summary
    .map(
      (d) => `
      <tr>
        <td><strong>${d.district}</strong> (${d.state})</td>
        <td>${d.rainfall_deviation_pct > 0 ? "+" : ""}${d.rainfall_deviation_pct}%</td>
        <td>${d.dry_spell_days} days</td>
        <td>${d.soil_moisture_pct}%</td>
        <td>${d.avg_crop_damage}%</td>
        <td>${d.high_critical_count} / ${d.farmer_count}</td>
        <td><strong>${d.avg_distress}</strong></td>
      </tr>`
    )
    .join("");

  // Schemes & Helplines
  $("helplines-grid").innerHTML = ov.helplines
    .map(
      (h) => `
      <div class="info-card">
        <h4>${h.name}</h4>
        <p><strong>Helpline:</strong> ${h.number}</p>
        <p><strong>Hours:</strong> ${h.hours}</p>
        <p>${h.purpose}</p>
      </div>`
    )
    .join("");

  $("schemes-grid").innerHTML = ov.schemes
    .map(
      (s) => `
      <div class="info-card">
        <h4>${s.name}</h4>
        <p><strong>Addresses:</strong> ${s.problem_area}</p>
        <p>${s.benefit}</p>
        <p class="muted"><strong>Apply:</strong> ${s.how_to_apply}</p>
      </div>`
    )
    .join("");

  // Twilio banner
  const tw = ov.twilio_status;
  $("twilio-status-banner").innerHTML = tw.webhooks_ready_for_pstn
    ? `<strong>Twilio Ready:</strong> Live PSTN calling enabled from ${tw.twilio_phone_number}.`
    : `<strong>Interactive Call Simulator Active:</strong> ${tw.note}`;
}

function populateSelectors(ov) {
  const langs = Object.entries(ov.languages);
  const langOptions = langs.map(([code, meta]) => `<option value="${code}">${meta.name}</option>`).join("");
  $("global-language").innerHTML = langOptions;
  $("call-lang-select").innerHTML = langOptions;

  const states = [...new Set(ov.regions.map((r) => r.state))];
  const stateOpts = states.map((s) => `<option value="${s}">${s}</option>`).join("");
  $("filter-state").innerHTML = `<option value="All">All States</option>${stateOpts}`;
  $("form-state").innerHTML = stateOpts;
  $("price-state").innerHTML = stateOpts;

  const updateFormDistricts = () => {
    const selectedState = $("form-state").value;
    const filtered = ov.regions.filter((r) => r.state === selectedState);
    $("form-district").innerHTML = filtered
      .map((r) => `<option value="${r.district}">${r.district}</option>`)
      .join("");
  };
  updateFormDistricts();
  $("form-state").addEventListener("change", updateFormDistricts);

  const cropOpts = ov.crops.map((c) => `<option value="${c}">${c}</option>`).join("");
  $("filter-crop").innerHTML = `<option value="All">All Crops</option>${cropOpts}`;
  $("form-crop").innerHTML = cropOpts;
  $("price-crop").innerHTML = cropOpts;
}

async function loadFarmers() {
  const q = new URLSearchParams({
    distress_level: $("filter-level").value,
    state: $("filter-state").value,
    crop: $("filter-crop").value,
    search: $("filter-search").value,
    limit: "60",
  });
  const data = await api(`/api/farmers?${q.toString()}`);
  state.farmers = data.farmers;
  const tbody = $("farmer-tbody");
  tbody.innerHTML = state.farmers
    .map(
      (f) => `
      <tr data-id="${f.farmer_id}" class="${state.activeFarmer?.farmer_id === f.farmer_id ? "selected" : ""}">
        <td><strong>${f.name}</strong><br><span class="muted">${f.farmer_id}</span></td>
        <td>${f.district}<br><span class="muted">${f.primary_crop}</span></td>
        <td>${f.crop_damage_pct}%</td>
        <td><strong>${f.distress_score}</strong></td>
        <td><span class="badge badge-${f.distress_level}">${f.distress_level}</span></td>
      </tr>`
    )
    .join("");

  // Populate call dropdown
  $("call-farmer-select").innerHTML = state.farmers
    .map((f) => `<option value="${f.farmer_id}">${f.name} — ${f.district} (${f.distress_level} ${f.distress_score})</option>`)
    .join("");

  tbody.querySelectorAll("tr").forEach((tr) => {
    tr.addEventListener("click", () => selectFarmer(tr.dataset.id));
  });

  if (state.farmers.length && !state.activeFarmer) {
    await selectFarmer(state.farmers[0].farmer_id);
  }
}

async function selectFarmer(farmerId) {
  const detail = await api(`/api/farmers/${farmerId}`);
  state.activeDetail = detail;
  state.activeFarmer = detail.farmer;
  renderFarmerDetail(detail, "det");

  $("chat-farmer-context").textContent = `Farmer: ${detail.farmer.name} (${detail.farmer.district}, ${detail.farmer.primary_crop})`;
  $("call-farmer-select").value = detail.farmer.farmer_id;
  $("call-phone-input").value = detail.farmer.phone;

  document.querySelectorAll("#farmer-tbody tr").forEach((tr) => {
    tr.classList.toggle("selected", tr.dataset.id === farmerId);
  });
}

function renderFarmerDetail(detail, prefix) {
  const f = detail.farmer;
  const d = detail.distress_prediction;
  const s = detail.support_plan;

  if (prefix === "det") {
    $("det-name").textContent = `${f.name} (${f.farmer_id || "Custom"})`;
    $("det-meta").textContent = `${f.district}, ${f.state} • Crop: ${f.primary_crop} • Phone: ${f.phone}`;
    const pill = $("det-score-pill");
    pill.textContent = `${d.distress_score}/100 (${d.distress_level})`;
    pill.style.background =
      d.distress_level === "Critical" ? "#b91c1c" : d.distress_level === "High" ? "#ea580c" : d.distress_level === "Moderate" ? "#0369a1" : "#15803d";

    $("det-mini-stats").innerHTML = `
      <div class="mini-stat">Crop Damage<strong>${f.crop_damage_pct}%</strong></div>
      <div class="mini-stat">Rainfall Dev.<strong>${f.rainfall_deviation_pct > 0 ? "+" : ""}${f.rainfall_deviation_pct}%</strong></div>
      <div class="mini-stat">Debt / Income<strong>₹${Number(f.debt_inr).toLocaleString()} / ₹${Number(f.annual_income_inr).toLocaleString()}</strong></div>
      <div class="mini-stat">PMFBY Insured<strong>${f.has_pmfby_insurance ? "Yes" : "No"}</strong></div>
      <div class="mini-stat">KCC Card<strong>${f.has_kcc ? "Yes" : "No"}</strong></div>
      <div class="mini-stat">3-Mo Price<strong>₹${detail.price_forecast.forecasts[2].predicted_price_inr}/q (${detail.price_forecast.projected_change_pct > 0 ? "+" : ""}${detail.price_forecast.projected_change_pct}%)</strong></div>
    `;

    $("det-drivers").innerHTML = d.top_risk_factors.length
      ? d.top_risk_factors.map((r) => `<li><strong>${r.category} (${r.severity}):</strong> ${r.detail}</li>`).join("")
      : `<li>No major stress factors detected.</li>`;

    const actionsHtml = s.urgent_actions
      .map((a) => `<div class="action-box"><strong>[${a.priority}] ${a.title}</strong><br>${a.action}</div>`)
      .join("");
    const schemesHtml = s.matched_schemes
      .slice(0, 3)
      .map((sc) => `<div class="action-box"><strong>Scheme: ${sc.name}</strong><br>${sc.benefit}</div>`)
      .join("");
    $("det-actions").innerHTML = actionsHtml + schemesHtml;
  }
}

// --- Crop Price Forecast & Canvas Chart ---
async function loadPriceForecast() {
  const s = $("price-state").value || "Maharashtra";
  const c = $("price-crop").value || "Cotton";
  const res = await api(`/api/prices/predict?state=${encodeURIComponent(s)}&crop=${encodeURIComponent(c)}&horizon_months=3`);

  $("price-summary").innerHTML = `
    <div class="mini-stat">Current Mandi Price<strong>₹${res.current_mandi_price_inr}/q</strong></div>
    <div class="mini-stat">MSP Benchmark<strong>${res.msp_inr_quintal > 0 ? "₹" + res.msp_inr_quintal + "/q" : "Non-MSP"}</strong></div>
    <div class="mini-stat">3-Month ML Forecast<strong>₹${res.forecasts[2].predicted_price_inr}/q</strong></div>
    <div class="mini-stat">Projected Change<strong>${res.projected_change_pct > 0 ? "+" : ""}${res.projected_change_pct}% (${res.outlook})</strong></div>
  `;
  $("price-advice-box").innerHTML = `<strong>Market Advisory (${res.crop} — ${res.state}):</strong> ${res.market_advice}`;
  drawPriceChart(res);
}

function drawPriceChart(res) {
  const canvas = $("price-chart");
  const ctx = canvas.getContext("2d");
  const W = canvas.width;
  const H = canvas.height;
  ctx.clearRect(0, 0, W, H);

  const histPoints = res.recent_history.map((h) => ({ label: h.date.slice(0, 7), val: h.price, forecast: false }));
  const futPoints = res.forecasts.map((f) => ({ label: `+${f.month_ahead}m`, val: f.predicted_price_inr, forecast: true }));
  const all = [...histPoints, ...futPoints];
  const vals = all.map((p) => p.val);
  if (res.msp_inr_quintal > 0) vals.push(res.msp_inr_quintal);

  const minV = Math.min(...vals) * 0.92;
  const maxV = Math.max(...vals) * 1.08;
  const pad = { l: 64, r: 24, t: 24, b: 36 };
  const plotW = W - pad.l - pad.r;
  const plotH = H - pad.t - pad.b;

  const toX = (i) => pad.l + (i / Math.max(all.length - 1, 1)) * plotW;
  const toY = (v) => pad.t + plotH - ((v - minV) / Math.max(maxV - minV, 1)) * plotH;

  // Grid & Y labels
  ctx.strokeStyle = "#dce5d8";
  ctx.fillStyle = "#5a6d5f";
  ctx.font = "11px Segoe UI";
  for (let i = 0; i <= 4; i++) {
    const val = minV + ((maxV - minV) * i) / 4;
    const y = toY(val);
    ctx.beginPath();
    ctx.moveTo(pad.l, y);
    ctx.lineTo(W - pad.r, y);
    ctx.stroke();
    ctx.fillText(`₹${Math.round(val)}`, 8, y + 4);
  }

  // MSP line
  if (res.msp_inr_quintal > 0) {
    const ym = toY(res.msp_inr_quintal);
    ctx.save();
    ctx.setLineDash([6, 4]);
    ctx.strokeStyle = "#b45309";
    ctx.beginPath();
    ctx.moveTo(pad.l, ym);
    ctx.lineTo(W - pad.r, ym);
    ctx.stroke();
    ctx.fillStyle = "#b45309";
    ctx.fillText(`MSP ₹${res.msp_inr_quintal}`, W - 110, ym - 6);
    ctx.restore();
  }

  // Historical line
  ctx.strokeStyle = "#1b6b3a";
  ctx.lineWidth = 3;
  ctx.beginPath();
  histPoints.forEach((p, idx) => {
    const x = toX(idx), y = toY(p.val);
    if (idx === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.stroke();

  // Forecast dashed line
  ctx.save();
  ctx.setLineDash([6, 5]);
  ctx.strokeStyle = "#0369a1";
  ctx.lineWidth = 3;
  ctx.beginPath();
  const lastHistIdx = histPoints.length - 1;
  ctx.moveTo(toX(lastHistIdx), toY(histPoints[lastHistIdx].val));
  futPoints.forEach((p, i) => {
    ctx.lineTo(toX(lastHistIdx + 1 + i), toY(p.val));
  });
  ctx.stroke();
  ctx.restore();

  // Points + X labels
  all.forEach((p, idx) => {
    const x = toX(idx), y = toY(p.val);
    ctx.fillStyle = p.forecast ? "#0369a1" : "#1b6b3a";
    ctx.beginPath();
    ctx.arc(x, y, 4.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#1b2a1f";
    ctx.fillText(p.label, x - 18, H - 12);
    ctx.fillText(`₹${Math.round(p.val)}`, x - 18, y - 9);
  });
}

// --- Outbound Phone Call & IVR Simulator ---
async function triggerPhoneCall(farmerId = null, customFarmer = null) {
  const fId = farmerId || $("call-farmer-select").value || state.activeFarmer?.farmer_id;
  const phone = $("call-phone-input").value || state.activeFarmer?.phone || "+919876543210";
  const lang = $("call-lang-select").value || state.language;
  const preferTwilio = $("call-prefer-twilio").checked;

  switchTab("phone");
  $("sim-call-state").textContent = "Dialing...";
  const res = await api("/api/call/trigger", {
    method: "POST",
    body: JSON.stringify({
      phone_number: phone,
      farmer_id: fId,
      language: lang,
      prefer_real_twilio: preferTwilio,
      custom_farmer: customFarmer,
    }),
  });

  state.activeCallId = res.call_id;
  $("sim-call-state").textContent = `Connected: ${res.farmer_name} (${res.phone_number})`;
  $("sim-call-mode").textContent = res.mode === "twilio" ? "TWILIO PSTN" : "LIVE SIMULATOR";
  $("sim-transcript").textContent =
    (res.warning ? `[INFO] ${res.warning}\n\n` : "") + `[SYSTEM]: ${res.greeting_text}`;

  $("btn-sim-speak").disabled = false;
  $("btn-sim-replay").disabled = false;
  await refreshCallLogs();
  speakText(res.greeting_text, res.language);
}

async function sendIvrTurn(digit = null, speech = null) {
  if (!state.activeCallId) {
    alert("Start an outbound phone call first!");
    return;
  }
  const res = await api(`/api/call/${state.activeCallId}/ivr`, {
    method: "POST",
    body: JSON.stringify({ digit, speech }),
  });
  const transcriptEl = $("sim-transcript");
  transcriptEl.textContent += `\n\n[FARMER]: ${res.action_label}\n[SYSTEM]: ${res.spoken_text}`;
  transcriptEl.scrollTop = transcriptEl.scrollHeight;
  if (res.should_hangup) {
    $("sim-call-state").textContent = "Call Completed";
  }
  await refreshCallLogs();
  speakText(res.spoken_text, res.language);
}

async function refreshCallLogs() {
  const data = await api("/api/call/logs?limit=15");
  $("call-logs-tbody").innerHTML = data.logs
    .map(
      (l) => `
      <tr>
        <td>${l.call_id}</td>
        <td>${l.farmer_name}</td>
        <td>${l.phone_number}</td>
        <td><span class="badge badge-${l.distress_level}">${l.distress_score} (${l.distress_level})</span></td>
        <td>${l.mode}</td>
        <td>${l.status}</td>
        <td>${l.selected_option}</td>
      </tr>`
    )
    .join("");
}

// --- Voice-Assist Chatbot ---
function addBotMessage(text) {
  const box = $("chat-messages");
  const div = document.createElement("div");
  div.className = "msg msg-bot";
  div.textContent = text;
  box.appendChild(div);
  box.scrollTop = box.scrollHeight;
}

function addUserMessage(text) {
  const box = $("chat-messages");
  const div = document.createElement("div");
  div.className = "msg msg-user";
  div.textContent = text;
  box.appendChild(div);
  box.scrollTop = box.scrollHeight;
}

async function sendChatMessage(text) {
  const msg = text.trim();
  if (!msg) return;
  $("chat-input").value = "";
  addUserMessage(msg);
  state.chatHistory.push({ role: "user", content: msg });

  const resp = await api("/api/chat", {
    method: "POST",
    body: JSON.stringify({
      message: msg,
      language: state.language,
      farmer_id: state.activeFarmer?.farmer_id || null,
      history: state.chatHistory.slice(-6),
    }),
  });

  const replyText = resp.reply_localized || resp.reply_en;
  addBotMessage(replyText);
  state.chatHistory.push({ role: "assistant", content: replyText });

  renderQuickChips(resp.quick_replies || []);

  if (resp.suggested_action?.type === "initiate_phone_call") {
    await triggerPhoneCall(resp.suggested_action.farmer_id);
  } else if ($("auto-speak-toggle").checked) {
    speakText(replyText, resp.language);
  }
}

function renderQuickChips(chips) {
  $("quick-chips").innerHTML = chips
    .map((c) => `<button class="chip">${c}</button>`)
    .join("");
  $("quick-chips").querySelectorAll(".chip").forEach((btn) => {
    btn.addEventListener("click", () => sendChatMessage(btn.textContent));
  });
}

function startMicCapture(onResult) {
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRec) {
    alert("Browser speech recognition is unavailable here. Please type your message or use Chrome/Edge.");
    return null;
  }
  const rec = new SpeechRec();
  const meta = state.overview?.languages?.[state.language];
  rec.lang = meta?.bcp47 || "en-IN";
  rec.interimResults = false;
  rec.maxAlternatives = 1;
  rec.onresult = (event) => {
    const transcript = event.results[0][0].transcript;
    onResult(transcript);
  };
  rec.start();
  return rec;
}

function switchTab(tabName) {
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === tabName));
  document.querySelectorAll(".tab-content").forEach((c) => c.classList.toggle("active", c.id === `tab-${tabName}`));
}

function bindEvents() {
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => switchTab(tab.dataset.tab));
  });

  $("global-language").addEventListener("change", (e) => {
    state.language = e.target.value;
    $("call-lang-select").value = state.language;
  });

  ["filter-level", "filter-state", "filter-crop"].forEach((id) => {
    $(id).addEventListener("change", loadFarmers);
  });
  $("filter-search").addEventListener("input", () => {
    clearTimeout(window._searchTimer);
    window._searchTimer = setTimeout(loadFarmers, 250);
  });

  $("btn-call-selected").addEventListener("click", () => triggerPhoneCall(state.activeFarmer?.farmer_id));
  $("btn-quick-call-modal").addEventListener("click", () => triggerPhoneCall(state.activeFarmer?.farmer_id));
  $("btn-ask-about-farmer").addEventListener("click", () => {
    sendChatMessage(`Give me a full distress assessment and scheme plan for ${state.activeFarmer?.name}`);
  });

  // Custom assessment form
  $("custom-assess-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const payload = Object.fromEntries(fd.entries());
    [
      "farm_size_acres", "crop_damage_pct", "rainfall_deviation_pct", "dry_spell_days",
      "soil_moisture_pct", "annual_income_inr", "debt_inr", "loan_overdue_months",
      "scheme_awareness_score", "irrigation_access", "has_pmfby_insurance", "has_kcc", "price_gap_pct"
    ].forEach((k) => { payload[k] = Number(payload[k]); });
    payload.preferred_language = state.language;

    const res = await api("/api/predict/distress", {
      method: "POST",
      body: JSON.stringify(payload),
    });

    const d = res.distress_prediction;
    const s = res.support_plan;
    $("custom-assess-result").innerHTML = `
      <div class="detail-header">
        <div>
          <h3>${res.farmer.name}</h3>
          <p class="muted">${res.farmer.district}, ${res.farmer.state} • ${res.farmer.primary_crop}</p>
        </div>
        <div class="score-pill">${d.distress_score}/100 (${d.distress_level})</div>
      </div>
      <h4>Top Risk Factors</h4>
      <ul class="drivers-list">
        ${d.top_risk_factors.map((r) => `<li><strong>${r.category}:</strong> ${r.detail}</li>`).join("")}
      </ul>
      <h4>Recommended Actions &amp; Schemes</h4>
      ${s.urgent_actions.map((a) => `<div class="action-box"><strong>[${a.priority}] ${a.title}</strong><br>${a.action}</div>`).join("")}
      ${s.matched_schemes.map((sc) => `<div class="action-box"><strong>${sc.name}</strong><br>${sc.benefit}</div>`).join("")}
      <button id="btn-call-custom" class="btn btn-danger full-width">📞 Call ${res.farmer.name} (${res.farmer.phone})</button>
    `;
    $("btn-call-custom").addEventListener("click", () => {
      $("call-phone-input").value = res.farmer.phone;
      triggerPhoneCall(null, res.farmer);
    });
  });

  $("btn-run-price").addEventListener("click", loadPriceForecast);

  $("call-farmer-select").addEventListener("change", (e) => {
    const f = state.farmers.find((x) => x.farmer_id === e.target.value);
    if (f) $("call-phone-input").value = f.phone;
  });

  $("btn-place-call").addEventListener("click", () => triggerPhoneCall());
  $("btn-refresh-logs").addEventListener("click", refreshCallLogs);

  document.querySelectorAll(".key-btn").forEach((btn) => {
    btn.addEventListener("click", () => sendIvrTurn(btn.dataset.digit, null));
  });

  $("btn-sim-speak").addEventListener("click", () => {
    const rec = startMicCapture((transcript) => sendIvrTurn(null, transcript));
    if (rec) $("btn-sim-speak").textContent = "Listening...";
    if (rec) rec.onend = () => { $("btn-sim-speak").textContent = "🎙️ Speak on Call (Mic)"; };
  });

  $("btn-sim-replay").addEventListener("click", () => {
    if (state.lastSpokenText) speakText(state.lastSpokenText, state.language);
  });

  $("btn-send-chat").addEventListener("click", () => sendChatMessage($("chat-input").value));
  $("chat-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") sendChatMessage($("chat-input").value);
  });

  $("btn-mic").addEventListener("click", () => {
    const btn = $("btn-mic");
    const rec = startMicCapture((transcript) => {
      btn.classList.remove("listening");
      sendChatMessage(transcript);
    });
    if (rec) {
      btn.classList.add("listening");
      rec.onend = () => btn.classList.remove("listening");
    }
  });

  renderQuickChips([
    "What is my distress risk score?",
    "Predict my crop price for next 3 months",
    "Which government schemes am I eligible for?",
    "My crop was damaged by irregular rain",
    "Help with farm loan and debt",
    "Call me on my phone now",
  ]);
}

document.addEventListener("DOMContentLoaded", init);
