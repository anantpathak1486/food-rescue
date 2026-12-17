/* "I'm not a robot" checkbox that runs entirely in the page.
   Tick the box, read the distorted characters, type them. A correct answer gives a one-time proof
   that store.register() and store.login() spend. Wrong answers always get a new picture.

   const human = HumanCheck(document.getElementById("human"));
   human.token / human.reset() / human.setError("...") / human.focus()

   Honest limit: everything here runs in the visitor's browser, so a determined script can bypass it.
   It stops casual form-filling bots; real protection needs the server-side version. */
(() => {
  const ALPHABET = "ACDEFGHJKMNPQRTUVWXYZ2346794";   // no 0/O, 1/I/L, 5/S, 8/B
  const LENGTH = 5;
  const MIN_SOLVE_MS = 1200;                          // answering faster than this is not reading a picture
  const PROOF_MS = 10 * 60 * 1000;
  const INK = ["#f1eedd", "#b4e436", "#d9efa0", "#8fc21f", "#e9e3c0"];       // letters
  const NOISE = ["#6f8f4a", "#4d6b3a", "#8d988f", "#5f7a4a"];                     // dots and lines
  const proofs = new Map();                           // proof token -> expiry time

  const rand = (n) => crypto.getRandomValues(new Uint32Array(1))[0] % n;
  const between = (a, b) => a + (crypto.getRandomValues(new Uint32Array(1))[0] / 4294967296) * (b - a);
  const pick = (list) => list[rand(list.length)];

  function draw(canvas, code) {
    const W = 230, H = 76, k = 2;                     // drawn at 2x so it stays sharp
    canvas.width = W * k; canvas.height = H * k;
    canvas.style.width = W + "px"; canvas.style.height = H + "px";
    const c = canvas.getContext("2d");
    c.setTransform(k, 0, 0, k, 0, 0);
    c.fillStyle = "#0d140f"; c.fillRect(0, 0, W, H);

    for (let i = 0; i < 40; i++) {                    // speckle
      c.globalAlpha = 0.35; c.fillStyle = pick(NOISE);
      c.beginPath(); c.arc(between(0, W), between(0, H), between(0.6, 1.8), 0, 7); c.fill();
    }
    c.globalAlpha = 0.4; c.lineWidth = 1.2;           // wavy lines behind the letters
    for (let i = 0; i < 3; i++) {
      c.strokeStyle = pick(NOISE); c.beginPath();
      c.moveTo(0, between(10, H - 10));
      c.bezierCurveTo(W * 0.3, between(0, H), W * 0.65, between(0, H), W, between(10, H - 10));
      c.stroke();
    }
    c.globalAlpha = 1;
    const step = (W - 28) / LENGTH;
    [...code].forEach((ch, i) => {                    // each letter: own size, tilt, skew, colour
      const x = 16 + i * step + between(-2, 2), y = H / 2 + between(10, 15);
      c.save();
      c.translate(x, y);
      c.rotate((between(-16, 16) * Math.PI) / 180);
      c.transform(1, 0, Math.tan((between(-8, 8) * Math.PI) / 180), 1, 0, 0);
      c.font = `800 ${Math.round(between(33, 39))}px Georgia, "Times New Roman", serif`;
      c.fillStyle = pick(INK);
      c.fillText(ch, 0, 0);
      c.restore();
    });
    c.globalAlpha = 0.3; c.lineWidth = 1.1;           // two strokes over the top
    for (let i = 0; i < 2; i++) {
      c.strokeStyle = pick(NOISE); c.beginPath();
      c.moveTo(between(0, W), between(0, H)); c.lineTo(between(0, W), between(0, H)); c.stroke();
    }
    c.globalAlpha = 1;
  }

  window.HumanCheck = function (root) {
    const uid = "human-" + Math.random().toString(36).slice(2, 8);
    let code = null, shownAt = 0, token = null, expiryTimer = null;

    root.classList.add("human");
    root.dataset.state = "idle";
    root.innerHTML = `
      <div class="human-row">
        <button type="button" class="human-box" role="checkbox" aria-checked="false"
                aria-labelledby="${uid}-label" aria-describedby="${uid}-error">
          <span class="human-spin" aria-hidden="true"></span>
          <svg viewBox="0 0 20 20" fill="none" aria-hidden="true">
            <path d="M4.5 10.5l3.5 3.5 7.5-8" stroke="#0b1507" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
        </button>
        <span class="human-label" id="${uid}-label">I’m not a robot</span>
        <span class="human-note">Human check<br>runs in this page</span>
      </div>
      <div class="human-panel" hidden>
        <p class="lead">Type the 5 characters in the picture. Letters are not case sensitive.</p>
        <div class="human-image">
          <canvas role="img" aria-label="Distorted characters. Type them into the box below."></canvas>
          <button type="button" class="human-refresh" aria-label="Show a different picture">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M20 11a8 8 0 0 0-14.3-4.6L4 8"/><path d="M4 4v4h4"/><path d="M4 13a8 8 0 0 0 14.3 4.6L20 16"/><path d="M20 20v-4h-4"/>
            </svg>
          </button>
        </div>
        <div class="human-answer">
          <input type="text" maxlength="8" autocomplete="off" autocapitalize="characters" spellcheck="false"
                 placeholder="Characters" aria-label="Characters from the picture">
          <button type="button" class="btn btn-primary human-check-btn">Check</button>
        </div>
        <p class="human-msg" role="alert"></p>
      </div>
      <p class="field-error" id="${uid}-error" style="margin:0 16px 12px"></p>
    `;

    const $ = (s) => root.querySelector(s);
    const box = $(".human-box"), label = $(".human-label"), panel = $(".human-panel");
    const canvas = $("canvas"), refresh = $(".human-refresh"), input = $(".human-answer input");
    const checkBtn = $(".human-check-btn"), msg = $(".human-msg"), err = $(".field-error");

    const setState = (s) => { root.dataset.state = s; box.setAttribute("aria-checked", String(s === "verified")); };
    function setError(text) { err.textContent = text || ""; root.classList.toggle("invalid", Boolean(text)); }

    function newPicture() {
      code = Array.from({ length: LENGTH }, () => ALPHABET[rand(ALPHABET.length)]).join("");
      draw(canvas, code);
      shownAt = Date.now();
      input.value = "";
    }

    function open() {
      if (["verified", "challenge"].includes(root.dataset.state)) return;
      setError(""); msg.textContent = "";
      newPicture();
      panel.hidden = false;
      setState("challenge");
      input.focus();
    }

    function submit() {
      const answer = input.value.trim().replace(/\s+/g, "").toUpperCase();
      if (!answer) { msg.textContent = "Type the characters you see."; input.focus(); return; }
      if (Date.now() - shownAt < MIN_SOLVE_MS) { msg.textContent = "That was very fast. Look at the picture and try again."; return; }
      if (answer !== code) {
        msg.textContent = "The characters did not match. Try this new picture.";
        newPicture(); input.focus();
        return;
      }
      token = Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
      proofs.set(token, Date.now() + PROOF_MS);
      code = null;
      panel.hidden = true;
      setState("verified");
      setError("");
      clearTimeout(expiryTimer);
      expiryTimer = setTimeout(() => { reset(); setError("Your check expired. Tick the box again."); }, PROOF_MS - 30000);
    }

    function reset() {
      clearTimeout(expiryTimer);
      token = null; code = null;
      panel.hidden = true; msg.textContent = ""; input.value = "";
      setState("idle");
    }

    box.addEventListener("click", open);
    label.addEventListener("click", open);
    refresh.addEventListener("click", () => { msg.textContent = ""; newPicture(); input.focus(); });
    checkBtn.addEventListener("click", submit);
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); submit(); } });

    return {
      get token() { return token; },
      get verified() { return root.dataset.state === "verified"; },
      reset, setError, focus: () => box.focus(),
    };
  };

  /* Used by store.js: true once per valid proof. */
  window.HumanCheck.spend = function (proof) {
    const until = proofs.get(proof);
    if (!proof || !until) return false;
    proofs.delete(proof);
    return until > Date.now();
  };
})();
