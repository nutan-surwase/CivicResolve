/* CivicResolve Patch 68 — scoped multilingual dashboard audio reader.
 * Uses the browser Web Speech API; no external service or audio upload is required.
 * Reads each newly opened dashboard view once per session unless the user replays it.
 */
(function () {
  "use strict";
  if (window.__civicResolveAudioReaderInstalled) return;
  window.__civicResolveAudioReaderInstalled = true;

  const STORAGE_AUTO = "civicresolve_audio_auto";
  const STORAGE_MUTED = "civicresolve_audio_muted";
  const labels = {
    English: { autoOn:"Auto read: On", autoOff:"Auto read: Off", play:"▶ Play / Replay", pause:"Ⅱ Pause", resume:"▶ Resume", stop:"■ Stop", mute:"🔇 Mute", unmute:"🔊 Unmute", ready:"Audio reader ready", reading:"Reading this page…", paused:"Speech paused", stopped:"Speech stopped", finished:"Finished reading", unsupported:"This browser does not support text-to-speech.", noText:"No readable text found on this screen.", noVoice:"No suitable speech voice is installed. Check your device's text-to-speech settings." },
    Hindi: { autoOn:"स्वचालित वाचन: चालू", autoOff:"स्वचालित वाचन: बंद", play:"▶ चलाएँ / फिर सुनें", pause:"Ⅱ रोकें", resume:"▶ जारी रखें", stop:"■ बंद करें", mute:"🔇 आवाज़ बंद", unmute:"🔊 आवाज़ चालू", ready:"ऑडियो रीडर तैयार है", reading:"यह पृष्ठ पढ़ा जा रहा है…", paused:"वाचन रुका हुआ है", stopped:"वाचन बंद किया गया", finished:"वाचन पूरा हुआ", unsupported:"इस ब्राउज़र में टेक्स्ट-टू-स्पीच उपलब्ध नहीं है।", noText:"इस स्क्रीन पर पढ़ने योग्य टेक्स्ट नहीं मिला।", noVoice:"उपयुक्त आवाज़ उपलब्ध नहीं है। डिवाइस की टेक्स्ट-टू-स्पीच सेटिंग जाँचें।" },
    Marathi: { autoOn:"स्वयंचलित वाचन: सुरू", autoOff:"स्वयंचलित वाचन: बंद", play:"▶ वाचा / पुन्हा ऐका", pause:"Ⅱ थांबवा", resume:"▶ सुरू ठेवा", stop:"■ बंद करा", mute:"🔇 आवाज बंद", unmute:"🔊 आवाज सुरू", ready:"ऑडिओ रीडर तयार आहे", reading:"हे पान वाचले जात आहे…", paused:"वाचन थांबवले आहे", stopped:"वाचन बंद केले", finished:"वाचन पूर्ण झाले", unsupported:"या ब्राउझरमध्ये मजकूर-वाचन उपलब्ध नाही.", noText:"या स्क्रीनवर वाचण्यासारखा मजकूर नाही.", noVoice:"योग्य आवाज उपलब्ध नाही. डिव्हाइसची टेक्स्ट-टू-स्पीच सेटिंग तपासा." }
  };

  let autoEnabled = false; // Whole-page reading is manual only; focused prompts are handled by app.js.
  let muted = localStorage.getItem(STORAGE_MUTED) === "on";
  let currentUtterance = null;
  let chunks = [];
  let chunkIndex = 0;
  let runId = 0;
  let status = "idle";
  let activeViewKey = "";
  let pendingTimer = 0;
  let manuallyStarted = false;

  const language = () => {
    const value = localStorage.getItem("civicresolve_language") || document.documentElement.lang || "en";
    if (/marathi|^mr/i.test(value)) return "Marathi";
    if (/hindi|^hi/i.test(value)) return "Hindi";
    return "English";
  };
  const copy = () => labels[language()] || labels.English;
  const locale = () => ({ English:"en-IN", Hindi:"hi-IN", Marathi:"mr-IN" }[language()]);
  const voiceFor = () => {
    const voices = window.speechSynthesis?.getVoices?.() || [];
    const wanted = locale().toLowerCase();
    const base = wanted.slice(0,2);
    return voices.find(v => (v.lang || "").toLowerCase() === wanted)
      || voices.find(v => (v.lang || "").toLowerCase().startsWith(base + "-"))
      || (language() === "Marathi" ? voices.find(v => (v.lang || "").toLowerCase().startsWith("hi-")) : null)
      || null;
  };
  const visibleView = () => {
    const shell = document.querySelector("#appShell");
    if (!shell || shell.hidden) return null;
    return [...shell.querySelectorAll(".view.active")].find(el => el.getClientRects().length) || null;
  };
  const getViewKey = view => `${sessionStorage.getItem("civicresolve_role") || "workspace"}:${view?.id || "view"}:${language()}`;
  function readableText(view) {
    if (!view) return "";
    const clone = view.cloneNode(true);
    clone.querySelectorAll("button,input,select,textarea,option,script,style,[aria-hidden='true'],.audio-reader-controls").forEach(el => el.remove());
    clone.querySelectorAll("[hidden],.hidden").forEach(el => el.remove());
    return String(clone.innerText || clone.textContent || "")
      .replace(/\s+/g, " ").replace(/([.!?।])\s*/g, "$1\n").trim().slice(0, 9000);
  }
  function splitText(text) {
    const sentences = text.split(/\n+/).map(x => x.trim()).filter(Boolean);
    const result = [];
    let part = "";
    for (const sentence of sentences) {
      if ((part + " " + sentence).trim().length > 320 && part) { result.push(part); part = sentence; }
      else part = (part + " " + sentence).trim();
    }
    if (part) result.push(part);
    return result;
  }
  function renderControls() {
    const c = copy();
    const auto = document.querySelector("#crAudioAuto");
    const pause = document.querySelector("#crAudioPause");
    const mute = document.querySelector("#crAudioMute");
    const play = document.querySelector("#crAudioPlay");
    if (!auto) return;
    if (play) play.textContent = c.play;
    auto.textContent = autoEnabled ? c.autoOn : c.autoOff;
    auto.setAttribute("aria-pressed", String(autoEnabled));
    pause.textContent = status === "paused" ? c.resume : c.pause;
    pause.disabled = status !== "speaking" && status !== "paused";
    mute.textContent = muted ? c.unmute : c.mute;
    const statusEl = document.querySelector("#crAudioStatus");
    if (statusEl && !statusEl.dataset.custom) statusEl.textContent = c.ready;
  }
  function setStatus(next, customText) {
    status = next;
    const el = document.querySelector("#crAudioStatus");
    if (el) { el.textContent = customText || copy()[next] || copy().ready; el.dataset.custom = customText ? "yes" : ""; }
    renderControls();
  }
  function cancelSpeech(nextStatus = "stopped") {
    runId++;
    if (window.speechSynthesis) window.speechSynthesis.cancel();
    currentUtterance = null;
    chunks = [];
    chunkIndex = 0;
    setStatus(nextStatus);
  }
  function speakNext(run) {
    if (run !== runId) return;
    if (chunkIndex >= chunks.length) {
      currentUtterance = null;
      setStatus("finished");
      return;
    }
    const utterance = new SpeechSynthesisUtterance(chunks[chunkIndex++]);
    utterance.lang = locale();
    const voice = voiceFor();
    if (voice) { utterance.voice = voice; utterance.lang = voice.lang || locale(); }
    utterance.rate = language() === "Marathi" ? 0.84 : language() === "Hindi" ? 0.88 : 0.94;
    utterance.volume = muted ? 0 : 1;
    currentUtterance = utterance;
    utterance.onend = () => { if (run === runId) speakNext(run); };
    utterance.onerror = event => {
      if (run !== runId || event.error === "canceled" || event.error === "interrupted") return;
      currentUtterance = null;
      setStatus("ready", copy().noVoice);
    };
    try {
      if (window.speechSynthesis.paused) window.speechSynthesis.resume();
      window.speechSynthesis.speak(utterance);
      setStatus("speaking");
    } catch (_) { setStatus("ready", copy().unsupported); }
  }
  function startReading(force) {
    if (!("speechSynthesis" in window) || !("SpeechSynthesisUtterance" in window)) {
      setStatus("ready", copy().unsupported); return;
    }
    const view = visibleView();
    const text = readableText(view);
    if (!text) { setStatus("ready", copy().noText); return; }
    if (!force && !autoEnabled) return;
    cancelSpeech("ready");
    chunks = splitText(text);
    chunkIndex = 0;
    manuallyStarted = !!force;
    const run = ++runId;
    // Cancel any welcome/voice prompt already in the browser queue before this scoped read begins.
    window.speechSynthesis.cancel();
    setStatus("speaking");
    window.setTimeout(() => speakNext(run), 180);
  }
  function scheduleAutoRead() {
    window.clearTimeout(pendingTimer);
    const view = visibleView();
    if (!view) return;
    const key = getViewKey(view);
    if (key === activeViewKey && status === "speaking") return;
    activeViewKey = key;
    cancelSpeech("ready");
    if (!autoEnabled) return;
    let alreadyRead = false;
    try { alreadyRead = sessionStorage.getItem("civicresolve_audio_read:" + key) === "yes"; } catch (_) {}
    if (alreadyRead) return;
    pendingTimer = window.setTimeout(() => {
      if (!autoEnabled || getViewKey(visibleView()) !== key) return;
      const text = readableText(visibleView());
      if (!text) return;
      try { sessionStorage.setItem("civicresolve_audio_read:" + key, "yes"); } catch (_) {}
      startReading(false);
    }, 650);
  }

  function mount() {
    if (document.querySelector(".audio-reader-controls")) return;
    const panel = document.createElement("aside");
    panel.className = "audio-reader-controls";
    panel.setAttribute("role", "group");
    panel.setAttribute("aria-label", "Audio reading controls");
    panel.innerHTML = `
      <button type="button" id="crAudioAuto" aria-pressed="false"></button>
      <button type="button" id="crAudioPlay"></button>
      <button type="button" id="crAudioPause" disabled></button>
      <button type="button" id="crAudioStop"></button>
      <button type="button" id="crAudioMute" aria-pressed="false"></button>
      <span id="crAudioStatus" role="status" aria-live="polite"></span>`;
    document.body.appendChild(panel);
    const autoControl=panel.querySelector("#crAudioAuto"); if(autoControl) autoControl.hidden=true;
    const play = document.querySelector("#crAudioPlay");
    play.addEventListener("click", () => startReading(true));
    document.querySelector("#crAudioAuto").addEventListener("click", () => {
      autoEnabled = !autoEnabled;
      localStorage.setItem(STORAGE_AUTO, autoEnabled ? "on" : "off");
      if (!autoEnabled) cancelSpeech("stopped"); else { activeViewKey = ""; scheduleAutoRead(); }
      renderControls();
    });
    document.querySelector("#crAudioPause").addEventListener("click", () => {
      if (!window.speechSynthesis) return;
      if (status === "paused") { window.speechSynthesis.resume(); setStatus("speaking"); }
      else if (status === "speaking") { window.speechSynthesis.pause(); setStatus("paused"); }
    });
    document.querySelector("#crAudioStop").addEventListener("click", () => cancelSpeech("stopped"));
    document.querySelector("#crAudioMute").addEventListener("click", () => {
      muted = !muted;
      localStorage.setItem(STORAGE_MUTED, muted ? "on" : "off");
      if (currentUtterance) currentUtterance.volume = muted ? 0 : 1;
      renderControls();
    });
    play.textContent = copy().play;
    renderControls();
  }

  function init() {
    mount();
    const observer = new MutationObserver(records => {
      if (records.some(r => r.type === "attributes" && ((r.attributeName === "class" && r.target.classList?.contains("view")) || r.target === document.documentElement || r.target.id === "appShell"))) {
        scheduleAutoRead();
      }
    });
    const shell = document.querySelector("#appShell");
    if (shell) observer.observe(shell, { subtree:true, attributes:true, attributeFilter:["class", "hidden"] });
    observer.observe(document.documentElement, { attributes:true, attributeFilter:["lang"] });
    document.querySelector("#languageSwitch")?.addEventListener("change", () => {
      cancelSpeech("ready"); activeViewKey = "";
      window.setTimeout(scheduleAutoRead, 250);
    });
    window.addEventListener("beforeunload", () => cancelSpeech("stopped"));
    window.addEventListener("civicresolve-audio-stop", () => cancelSpeech("stopped"));
    scheduleAutoRead();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init, { once:true });
  else init();
})();
