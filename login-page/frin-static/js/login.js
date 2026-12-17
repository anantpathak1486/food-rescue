(() => {
  const $ = (sel) => document.querySelector(sel);
  const form = $("#login-form");
  const banner = $("#form-banner");
  const human = HumanCheck($("#human"));
  const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/;

  function setError(name, message) {
    const slot = $("#err-" + name);
    if (slot) slot.textContent = message || "";
    const el = form.elements[name];
    if (el) el.setAttribute("aria-invalid", message ? "true" : "false");
  }
  function showBanner(text) { banner.textContent = text || ""; banner.hidden = !text; }

  if (store.me()) { location.replace("dashboard.html"); return; }
  wirePasswordToggle($("#toggle-pw"), form.elements.password);

  // Only same-site paths are allowed as a return address.
  function safeNext() {
    const next = new URLSearchParams(location.search).get("next");
    return next && /^[A-Za-z0-9_\-]+\.html$/.test(next) ? next : null;
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    showBanner(""); setError("email"); setError("password"); human.setError("");

    const email = form.elements.email.value.trim();
    const password = form.elements.password.value;
    let bad = null;
    if (!EMAIL_RE.test(email)) { setError("email", "Enter the email you registered with."); bad = bad || form.elements.email; }
    if (!password) { setError("password", "Enter your password."); bad = bad || form.elements.password; }
    if (!human.token) { human.setError("Tick “I’m not a robot” to continue."); bad = bad || { focus: human.focus }; }
    if (bad) { bad.focus(); return; }

    const btn = $("#submit-btn");
    btn.disabled = true; btn.setAttribute("aria-busy", "true");
    $("#submit-label").textContent = "Logging in…";

    const res = await store.login({ email, password, captcha_token: human.token });

    if (res.ok) {
      window.location.href = safeNext() || res.data.redirect;
      return;
    }

    human.reset();                                   // the proof is single-use
    btn.disabled = false; btn.removeAttribute("aria-busy");
    $("#submit-label").textContent = "Log in";
    const fields = res.data.fields || {};
    Object.entries(fields).forEach(([k, v]) => (k === "captcha" ? human.setError(v) : setError(k, v)));
    showBanner(res.data.error || "Something went wrong. Try again.");
  });
})();
