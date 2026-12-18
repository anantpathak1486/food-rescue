/* Drop-in replacement for login-page/frin-static/js/store.js that talks to the connector gateway
   instead of keeping accounts in localStorage. Same window.store API, same { ok, status, data } results,
   so register.html, login.html and their scripts need no changes.

   Gateway address: set window.FRIN_GATEWAY before this script loads, otherwise http://localhost:5001. */
(() => {
  const GATEWAY = (window.FRIN_GATEWAY || "http://localhost:5001").replace(/\/$/, "");
  const SESSION_KEY = "frin_session";
  const BUSINESS_TYPES = ["Restaurant", "Bakery", "Cafe", "Hotel or catering", "Grocery or supermarket", "Other"];
  const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/;
  const PHONE_RE = /^\+?[0-9][0-9 ()\-]{8,18}[0-9]$/;

  const clean = (v) => String(v ?? "").trim().replace(/\s+/g, " ");
  const result = (status, data) => ({ ok: status < 400, status, data });

  async function call(method, path, body, token) {
    const headers = { "Content-Type": "application/json" };
    if (token) headers.Authorization = "Bearer " + token;
    try {
      const res = await fetch(GATEWAY + path, { method, headers, body: body ? JSON.stringify(body) : undefined });
      let data = {};
      try { data = await res.json(); } catch (e) { /* empty body */ }
      return result(res.status, data);
    } catch (e) {
      return result(503, { error: "Cannot reach the connector at " + GATEWAY + ". Start it with start_all.py and try again." });
    }
  }

  // Quick checks so people get instant feedback. The gateway repeats every rule.
  function passwordProblem(pw) {
    if (pw.length < 8) return "Use at least 8 characters.";
    if (pw.length > 128) return "Use 128 characters or fewer.";
    if (!/[A-Za-z]/.test(pw) || !/\d/.test(pw)) return "Include at least one letter and one number.";
    return "";
  }
  function validate(d) {
    const e = {};
    if (!["BUSINESS", "NGO"].includes(d.role)) e.role = "Choose Food business or NGO / shelter.";
    if (d.full_name.length < 2) e.full_name = "Enter your full name.";
    if (!EMAIL_RE.test(d.email)) e.email = "Enter a valid email address, like name@example.com.";
    if (!PHONE_RE.test(d.phone)) e.phone = "Enter a phone number with 10 to 15 digits.";
    if (passwordProblem(d.password)) e.password = passwordProblem(d.password);
    if (d.address.length < 8) e.address = "Enter the full street address, including the city.";
    if (d.role === "BUSINESS") {
      if (d.business_name.length < 2) e.business_name = "Enter the name of your business.";
      if (!BUSINESS_TYPES.includes(d.business_type)) e.business_type = "Choose the type that fits best.";
    } else if (d.role === "NGO") {
      if (d.org_name.length < 2) e.org_name = "Enter the name of your organisation.";
      if (d.contact_person.length < 2) e.contact_person = "Enter the name of the contact person.";
      const cap = Number(d.storage_capacity);
      if (!(cap > 0 && cap <= 1000000)) e.storage_capacity = "Enter how many kilograms you can store, like 250.";
    }
    return e;
  }

  /* Address to latitude/longitude through OpenStreetMap, best effort (same as the local store). */
  async function geocode(address) {
    try {
      const ctl = new AbortController();
      const timer = setTimeout(() => ctl.abort(), 4000);
      const res = await fetch("https://nominatim.openstreetmap.org/search?format=json&limit=1&q=" + encodeURIComponent(address),
                              { signal: ctl.signal, headers: { Accept: "application/json" } });
      clearTimeout(timer);
      const hit = (await res.json())[0];
      if (hit) return { latitude: Number(hit.lat), longitude: Number(hit.lon) };
    } catch (e) { /* offline or blocked */ }
    return { latitude: null, longitude: null };
  }

  // ---------- session kept in this browser: the token plus a copy of the user, so me() can stay synchronous ----------
  function readSession() {
    try {
      const s = JSON.parse(localStorage.getItem(SESSION_KEY));
      return s && s.expires > Date.now() ? s : null;
    } catch (e) { return null; }
  }
  function startSession(data, status) {
    localStorage.setItem(SESSION_KEY, JSON.stringify({
      token: data.token, user: data.user, business_id: data.business_id,
      expires: Date.now() + (data.expires_in || 8 * 3600) * 1000 }));
    // Business users continue in the business pages, which run on the gateway (a different origin),
    // so the session travels in the URL fragment (never sent to a server) to handoff.html.
    const redirect = data.role === "BUSINESS"
      ? GATEWAY + "/handoff.html#token=" + encodeURIComponent(data.token) + "&business_id=" + data.business_id
      : "dashboard.html";
    return result(status, { role: data.role, name: data.name, redirect });
  }

  window.store = {
    async emailAvailable(email) {
      email = clean(email).toLowerCase();
      if (!EMAIL_RE.test(email)) return result(200, { available: null });
      const r = await call("GET", "/auth/email-available?email=" + encodeURIComponent(email));
      return r.ok ? r : result(200, { available: null });          // if the gateway is down, the form still submits and shows the real error
    },

    async register(body) {
      if (clean(body.website)) return result(400, { error: "Registration could not be completed." });   // honeypot
      const d = {};
      ["role", "full_name", "email", "phone", "address", "business_name", "business_type",
       "org_name", "contact_person", "storage_capacity"].forEach((k) => (d[k] = clean(body[k])));
      d.role = d.role.toUpperCase();
      d.email = d.email.toLowerCase();
      d.password = String(body.password ?? "");
      const fields = validate(d);
      if (Object.keys(fields).length) return result(400, { error: "Please fix the highlighted fields.", fields });
      // The robot proof is spent last, so a typo elsewhere does not waste it.
      if (!HumanCheck.spend(body.captcha_token)) {
        return result(400, { error: "Confirm that you are not a robot.", fields: { captcha: "Confirm that you are not a robot, then try again." } });
      }
      const coords = await geocode(d.address);
      const r = await call("POST", "/auth/register", { ...d, ...coords });
      return r.ok ? startSession(r.data, r.status) : r;
    },

    async login({ email, password, captcha_token }) {
      email = clean(email).toLowerCase();
      const fields = {};
      if (!EMAIL_RE.test(email)) fields.email = "Enter the email you registered with.";
      if (!password) fields.password = "Enter your password.";
      if (Object.keys(fields).length) return result(400, { error: "Please fix the highlighted fields.", fields });
      if (!HumanCheck.spend(captcha_token)) {
        return result(400, { error: "Confirm that you are not a robot.", fields: { captcha: "Confirm that you are not a robot, then try again." } });
      }
      const r = await call("POST", "/auth/login", { email, password });
      return r.ok ? startSession(r.data, r.status) : r;
    },

    /* The signed-in user, or null. Synchronous: reads the copy saved at login. */
    me() {
      const s = readSession();
      return s ? s.user : null;
    },

    /* Asks the gateway whether the token is still good (call from pages that can wait). Signs out if not. */
    async verify() {
      const s = readSession();
      if (!s) return null;
      const r = await call("GET", "/auth/me", null, s.token);
      if (r.status === 401) { localStorage.removeItem(SESSION_KEY); return null; }
      return r.ok ? r.data : s.user;
    },

    /* Where a signed-in business user continues. */
    appUrl() {
      const s = readSession();
      return s && s.user.role === "BUSINESS"
        ? GATEWAY + "/handoff.html#token=" + encodeURIComponent(s.token) + "&business_id=" + s.business_id
        : null;
    },

    logout() {
      const s = readSession();
      localStorage.removeItem(SESSION_KEY);
      if (s) call("POST", "/auth/logout", null, s.token);
    },
  };
})();
