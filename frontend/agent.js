/* ADDITIVE: AI Agent Desk (new file). Uses its own scope; does not modify app.js behaviour. */
(function () {
const BASE = "https://civicresolve-u7ba.onrender.com/api/agent";
  const token = () => sessionStorage.getItem("civicresolve_token") || "";
  const q = s => document.querySelector(s);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  async function api(path, opt = {}, officer = false) {
    if (officer && !token()) throw new Error("Please sign in with a Department Officer account.");
    const r = await fetch(BASE + path, { ...opt, headers: { "Content-Type": "application/json", ...(token() ? { Authorization: `Bearer ${token()}` } : {}), ...(opt.headers || {}) } });
    const d = await r.json().catch(() => ({}));
    if (r.status === 401) { sessionStorage.removeItem("civicresolve_token"); sessionStorage.removeItem("civicresolve_role"); }
    if (!r.ok) throw new Error(d.detail || "Request failed"); return d;
  }
  const chip = (t, c = "") => `<span class="ag-chip ${c}">${esc(t)}</span>`;
  let draft = null, recorder = null, chunks = [];
  const preferredLanguage = () => localStorage.getItem("civicresolve_language") || "English";
  if (q("#agLang")) q("#agLang").value = preferredLanguage();

  document.querySelectorAll('[data-view="agent"]').forEach(b => b.addEventListener("click", () => { q("#pageTitle").textContent = "AI Agent Desk"; refreshAll(); }));

  async function status() {
    try {
      const s = await api("/status");
      q("#agStatus").innerHTML = `LLM: <b>${esc(s.llm)}</b> · Embeddings: <b>${esc(s.embeddings)}</b> · Langfuse: <b>${s.langfuse ? "ON" : "OFF (add keys)"}</b> · History cases: <b>${s.history_cases}</b> · Confidence threshold: <b>${s.confidence_threshold}</b> · Webhooks: <b>${esc(s.webhooks)}</b>` +
        (s.llm_error ? `<br><span style="color:var(--red)">LLM error → fallback active: ${esc(s.llm_error)}</span>` : "");
    } catch (e) { q("#agStatus").textContent = "Backend not reachable. Start uvicorn on port 8000."; }
  }

  q("#agAnalyze").addEventListener("click", async () => {
    const text = q("#agText").value.trim(); if (text.length < 5) return alert("Please describe your concern.");
    q("#agAnalyze").disabled = true; q("#agDraft").innerHTML = "Analyzing…";
    try {
      const d = await api("/analyze", { method: "POST", body: JSON.stringify({ text, language: q("#agLang").value, location: q("#agLoc").value }) });
      draft = d; const x = d.draft;
      q("#agDraft").innerHTML = `<div class="ag-box"><b>Draft understood by the Intake Agent</b> ${chip(d.mode, d.mode === "llm" ? "green" : "amber")}<br><small>${esc(d.model)}</small>
        <p>${esc(x.summary)}</p>
        <label>Category <select id="agCat">${d.categories.map(c => `<option value="${esc(c.id)}" ${c.id === x.category_id ? "selected" : ""}>${esc(c.name)}</option>`).join("")}</select></label>
        <div class="ag-row"><label>Location <input id="agLoc2" value="${esc(x.location || q("#agLoc").value)}"></label>
        <label>Urgency <select id="agUrg">${["Low", "Medium", "High", "Critical"].map(u => `<option ${u === x.urgency ? "selected" : ""}>${u}</option>`).join("")}</select></label>
        <label>People affected <input id="agAff" type="number" min="1" value="${x.affected_count}"></label></div>
        ${x.missing_details.length ? `<p>${chip("Missing details", "amber")} ${x.missing_details.map(esc).join(", ")}</p>` : ""}
        ${x.sensitive ? `<p>${chip("Sensitive case – a human officer will handle this", "red")}</p>` : ""}
        <small>Confidence ${(d.confidence * 100).toFixed(0)}% · Similar past cases: ${d.similar_cases.map(c => esc(c.case_id) + " (" + c.similarity + ")").join(", ") || "none"}</small>
        <p><small>${esc(d.note)}</small></p>
        <label>Your name (optional) <input id="agName" value="Citizen"></label>
        <button class="ag-btn" id="agConfirm">✓ Confirm & submit</button></div>`;
      q("#agConfirm").addEventListener("click", submit);
    } catch (e) { q("#agDraft").textContent = e.message; }
    q("#agAnalyze").disabled = false;
  });

  async function submit() {
    q("#agConfirm").disabled = true;
    try {
      const r = await api("/submit", { method: "POST", body: JSON.stringify({ name: q("#agName").value, language: q("#agLang").value, text: q("#agText").value, category_id: q("#agCat").value,
        location: q("#agLoc2").value, urgency: q("#agUrg").value, affected_count: +q("#agAff").value || 1, confirmed: true }) });
      const c = r.decision === "AUTO_RESOLVED" ? "green" : r.decision === "HUMAN_REVIEW" ? "red" : "";
      q("#agResult").innerHTML = `<div class="ag-panel"><h2>Reference: ${esc(r.grievance_id)}</h2>
        ${chip(r.decision, c)} ${chip(r.status)} ${chip("Priority " + r.priority)} ${r.duplicate_group ? chip("Grouped with " + r.duplicate_group, "amber") : ""}
        <p>${esc(r.message)}</p>
        <div class="ag-box"><b>Why this decision? (explainability)</b><br>Policy rule <span class="ag-mono">${esc(r.policy_rule)}</span>: ${esc(r.policy_reason)}<br>
        <small>Confidence ${(r.confidence * 100).toFixed(0)}% = model ${r.confidence_parts.model_self_confidence} · retrieval agreement ${r.confidence_parts.retrieval_agreement} · top similarity ${r.confidence_parts.top1_similarity}</small>
        <div class="ag-bar"><i style="width:${r.confidence * 100}%"></i></div></div>
        <div class="ag-box"><b>Retrieved past cases (evidence, not the final decision)</b>${r.retrieved_cases.map(x => `<br><span class="ag-mono">${esc(x.case_id)} · sim ${x.similarity} · ${esc(x.category)} · ${esc(x.resolution || "-")}</span>`).join("")}</div>
        <div class="ag-box"><b>Actions executed</b>${r.actions.map(a => `<br>${esc(a.event)} → ${esc(a.department)} (${esc(a.delivery)}, ${esc(a.status)}) · notification simulated`).join("")}</div>
        <small>Trace: ${r.trace_url ? `<a href="${esc(r.trace_url)}" target="_blank">open in Langfuse</a>` : "local trace only (Langfuse keys not set)"} · ID ${esc(r.trace_id)}</small>
        <div class="ag-row" style="margin-top:12px"><button class="ag-btn" data-act="confirm" data-id="${esc(r.grievance_id)}">👍 Confirm resolution</button><button class="ag-btn red" data-act="dispute" data-id="${esc(r.grievance_id)}">⚠ Dispute / reopen</button></div></div>`;
      q("#agDraft").innerHTML = ""; refreshAll();
    } catch (e) { alert(e.message); q("#agConfirm").disabled = false; }
  }

  document.addEventListener("click", async e => {
    const b = e.target.closest("[data-act]"); if (!b) return; const id = b.dataset.id;
    try {
      if (b.dataset.act === "confirm") alert((await api(`/grievances/${id}/confirm`, { method: "POST" })).message);
      if (b.dataset.act === "dispute") { const reason = prompt("Why do you dispute this resolution?", "Problem is not fixed"); if (reason === null) return; alert((await api(`/grievances/${id}/dispute`, { method: "POST", body: JSON.stringify({ reason }) })).message); }
      if (b.dataset.act === "trace") showTrace(id);
      if (b.dataset.act === "age") { await api(`/demo/age/${id}?days=${b.dataset.days}`, { method: "POST" }, true); }
      if (["dispute", "age"].includes(b.dataset.act)) refreshAll();
    } catch (er) { alert(er.message); }
  });

  async function showTrace(id) {
    const t = await api(`/trace/${id}`, {}, true);
    q("#agTrace").innerHTML = `<div class="ag-box"><b>Agentic trace for ${esc(id)}</b> ${t.langfuse_url ? `· <a href="${esc(t.langfuse_url)}" target="_blank">Langfuse</a>` : ""}
      ${t.spans.map(s => `<div class="ag-box"><b>${esc(s.step)}</b> ${chip(s.kind)} <small>${esc(s.model || "")}</small><div class="ag-mono">in: ${esc(s.input).slice(0, 400)}</div><div class="ag-mono">out: ${esc(s.output).slice(0, 600)}</div></div>`).join("")}
      <b>Audit (actor / model / confidence / time / reasoning)</b>${t.audit.map(a => `<div class="ag-mono">${esc(a.actor)} · ${esc(a.model)} · ${a.confidence} · ${esc(a.timestamp)} · ${esc(a.action)}: ${esc(a.reasoning)}</div>`).join("")}</div>`;
    q("#agTrace").scrollIntoView({ behavior: "smooth" });
  }

  async function officerQueue() {
    try {
      const d = await api("/queue", {}, true);
      q("#agQueue").innerHTML = `<table class="ag-table"><thead><tr><th>CASE</th><th>AI SUMMARY</th><th>SENTIMENT</th><th>CONF.</th><th>POLICY GATE</th><th>PRIORITY</th><th>SLA RISK</th><th>GROUP</th><th></th></tr></thead><tbody>` +
        d.items.map(i => `<tr><td><b>${esc(i.id)}</b><br><small>${esc(i.name)}<br>${esc(i.location)}</small><br>${chip(i.status, i.status === "Human Review" ? "red" : i.status === "Escalated" ? "amber" : "")}</td>
        <td>${esc(i.summary || i.description)}</td><td>${esc(i.sentiment || "-")}</td><td>${i.confidence != null ? Math.round(i.confidence * 100) + "%" : "-"}</td>
        <td><span class="ag-mono">${esc(i.policy_rule || "-")}</span><br><small>${esc(i.policy_reason || "")}</small></td>
        <td title="${esc(i.priority_reason || "")}">${i.priority ?? "-"}</td><td>${i.risk_level ? chip(i.risk_level, ["HIGH", "BREACHED"].includes(i.risk_level) ? "red" : "") : "-"}<br><small>${esc(i.risk_reason || "")}</small></td>
        <td>${esc(i.duplicate_group || "-")}</td><td><button class="ag-btn alt" data-act="trace" data-id="${esc(i.id)}">Trace</button><br><button class="ag-btn alt" style="margin-top:4px" data-act="age" data-days="3" data-id="${esc(i.id)}" title="Demo only: age case by 3 days">+3d</button></td></tr>`).join("") + `</tbody></table>`;
      q("#agGroups").innerHTML = d.duplicate_groups.length ? d.duplicate_groups.map(g => chip(`${g.group}: ${g.members} related reports`, "amber")).join("") : "<small>No duplicate groups yet.</small>";
    } catch (e) { q("#agQueue").textContent = e.message; }
  }
  async function logs() {
    try {
      const d = await api("/webhooks", {}, true), a = await api("/sla/alerts", {}, true), h = await api("/hotspots");
      q("#agLogs").innerHTML = d.webhooks.slice(0, 12).map(w => `<div class="ag-mono">${esc(w.timestamp.slice(11, 19))} · ${esc(w.event)} → ${esc(w.department)} · ${esc(w.delivery)} · ${esc(w.status)} · ${esc(w.grievance_id)}</div>`).join("") || "<small>No actions yet.</small>";
      q("#agAlerts").innerHTML = a.map(x => `<div class="ag-box">${chip(x.level, "red")} <b>${esc(x.grievance_id)}</b><br><small>${esc(x.message)}</small></div>`).join("") || "<small>No SLA alerts.</small>";
      const mx = Math.max(1, ...h.map(x => x.n));
      q("#agHot").innerHTML = h.map(x => `<div><small>${esc(x.location)} · ${esc(x.category)} (${x.n})</small><div class="ag-bar"><i style="width:${x.n / mx * 100}%"></i></div></div>`).join("") || "<small>No data.</small>";
    } catch (e) { }
  }
  function refreshAll() { status(); officerQueue(); logs(); }
  q("#agRefresh").addEventListener("click", refreshAll);
  q("#agScan").addEventListener("click", async () => { const r = await api("/sla/scan", { method: "POST" }, true); alert(`SLA scan complete: ${r.results.length} case(s) at HIGH/BREACHED risk.`); refreshAll(); });

  // Voice: record audio and send for server-side (Gemini) transcription — better for Marathi than browser speech API
  q("#agMic").addEventListener("click", async () => {
    const btn = q("#agMic");
    if (recorder && recorder.state === "recording") { recorder.stop(); return; }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true }); chunks = []; recorder = new MediaRecorder(stream);
      recorder.ondataavailable = e => chunks.push(e.data);
      recorder.onstop = async () => {
        stream.getTracks().forEach(t => t.stop()); btn.textContent = "🎙 Speak"; q("#agVoiceMsg").textContent = "Transcribing…";
        const blob = new Blob(chunks, { type: recorder.mimeType }), buf = new Uint8Array(await blob.arrayBuffer()); let bin = ""; buf.forEach(b => bin += String.fromCharCode(b));
        try { const r = await api("/transcribe", { method: "POST", body: JSON.stringify({ audio_base64: btoa(bin), mime_type: recorder.mimeType, language: q("#agLang").value }) }); q("#agText").value = r.text; q("#agVoiceMsg").textContent = "Transcribed by " + r.model + ". Please check the text."; }
        catch (e) { q("#agVoiceMsg").textContent = e.message; }
      };
      recorder.start(); btn.textContent = "⏹ Stop"; q("#agVoiceMsg").textContent = "Listening… speak in Marathi, Hindi or English.";
    } catch (e) { q("#agVoiceMsg").textContent = "Microphone not available: " + e.message; }
  });
})();
