/* "I'm not a robot" checkbox.
   Click the box, read the distorted characters, type them, and the server returns a
   one-time proof. Register and Login send that proof along with the form.

   const human = HumanCheck(document.getElementById("human"));
   human.token      -> proof string, or null until verified
   human.reset()    -> go back to the unticked state (call after a form is rejected)
   human.setError() -> show a message under the widget
*/
window.HumanCheck = function (root) {
  const uid = "human-" + Math.random().toString(36).slice(2, 8);
  let challenge = null;
  let token = null;
  let expiryTimer = null;

  root.classList.add("human");
  root.dataset.state = "idle";
  root.innerHTML = `
    <div class="human-row">
      <button type="button" class="human-box" role="checkbox" aria-checked="false"
              aria-labelledby="${uid}-label" aria-describedby="${uid}-error">
        <span class="human-spin" aria-hidden="true"></span>
        <svg viewBox="0 0 20 20" fill="none" aria-hidden="true">
          <path d="M4.5 10.5l3.5 3.5 7.5-8" stroke="#fff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
      </button>
      <span class="human-label" id="${uid}-label">I’m not a robot</span>
      <span class="human-note">Human check<br>runs on this computer</span>
    </div>
    <div class="human-panel" hidden>
      <p class="lead">Type the 5 characters in the picture. Letters are not case sensitive.</p>
      <div class="human-image">
        <img alt="Distorted characters. Type them into the box below." width="230" height="76">
        <button type="button" class="human-refresh" aria-label="Show a different picture">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M20 11a8 8 0 0 0-14.3-4.6L4 8"/><path d="M4 4v4h4"/><path d="M4 13a8 8 0 0 0 14.3 4.6L20 16"/><path d="M20 20v-4h-4"/>
          </svg>
        </button>
      </div>
      <div class="human-answer">
        <input type="text" inputmode="text" maxlength="8" autocomplete="off" autocapitalize="characters"
               spellcheck="false" placeholder="Characters" aria-label="Characters from the picture">
        <button type="button" class="btn btn-primary human-check-btn">Check</button>
      </div>
      <p class="human-msg" role="alert"></p>
    </div>
    <p class="field-error" id="${uid}-error" style="margin:0 16px 12px"></p>
  `;

  const box = root.querySelector(".human-box");
  const label = root.querySelector(".human-label");
  const panel = root.querySelector(".human-panel");
  const img = root.querySelector(".human-image img");
  const refresh = root.querySelector(".human-refresh");
  const input = root.querySelector(".human-answer input");
  const checkBtn = root.querySelector(".human-check-btn");
  const msg = root.querySelector(".human-msg");
  const err = root.querySelector(".field-error");

  function setState(state) {
    root.dataset.state = state;
    box.setAttribute("aria-checked", String(state === "verified"));
  }

  function setError(text) {
    err.textContent = text || "";
    root.classList.toggle("invalid", Boolean(text));
  }

  function showPicture(data) {
    challenge = data.challenge;
    img.src = data.image;
    input.value = "";
  }

  async function open() {
    if (root.dataset.state === "loading" || root.dataset.state === "checking" || root.dataset.state === "verified") return;
    setError("");
    msg.textContent = "";
    setState("loading");
    const res = await api.get("/api/captcha/challenge");
    if (!res.ok) {
      setState("idle");
      setError(res.data.error || "Could not load the check. Try again.");
      return;
    }
    showPicture(res.data);
    panel.hidden = false;
    setState("challenge");
    input.focus();
  }

  async function submit() {
    const answer = input.value.trim();
    if (!answer) { msg.textContent = "Type the characters you see."; input.focus(); return; }
    setState("checking");
    msg.textContent = "";
    const res = await api.post("/api/captcha/verify", { challenge, answer });
    if (res.ok) {
      token = res.data.token;
      panel.hidden = true;
      setState("verified");
      setError("");
      clearTimeout(expiryTimer);
      expiryTimer = setTimeout(() => {      // proofs last 10 minutes on the server
        reset();
        setError("Your check expired. Tick the box again.");
      }, 9.5 * 60 * 1000);
      root.dispatchEvent(new CustomEvent("human:verified"));
      return;
    }
    setState("challenge");
    msg.textContent = res.data.error || "That did not work. Try again.";
    if (res.data.next) showPicture(res.data.next);   // wrong answers always get a new picture
    else open();
    input.focus();
  }

  async function newPicture() {
    msg.textContent = "";
    const res = await api.get("/api/captcha/challenge");
    if (res.ok) { showPicture(res.data); input.focus(); }
    else msg.textContent = res.data.error || "Could not load a new picture.";
  }

  function reset() {
    clearTimeout(expiryTimer);
    token = null;
    challenge = null;
    panel.hidden = true;
    msg.textContent = "";
    input.value = "";
    setState("idle");
  }

  box.addEventListener("click", open);
  label.addEventListener("click", open);
  refresh.addEventListener("click", newPicture);
  checkBtn.addEventListener("click", submit);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); submit(); }
  });

  return {
    get token() { return token; },
    get verified() { return root.dataset.state === "verified"; },
    reset,
    setError,
    focus: () => box.focus(),
  };
};
