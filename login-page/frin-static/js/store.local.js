/* Stand-in for the Flask API, kept in the browser (localStorage) so the pages run with no server.
   Every function returns { ok, status, data } like the real API will, so when the back end exists
   you only change the bodies in this file to fetch() calls. Pages do not need to change.

   Data lives in this browser only: clearing site data removes all accounts. */
(() => {
  const USERS_KEY = "frin_users";
  const SESSION_KEY = "frin_session";
  const SESSION_HOURS = 8;
  const BUSINESS_TYPES = ["Restaurant", "Bakery", "Cafe", "Hotel or catering", "Grocery or supermarket", "Other"];

  const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/;
  const PHONE_RE = /^\+?[0-9][0-9 ()\-]{8,18}[0-9]$/;

  const clean = (v) => String(v ?? "").trim().replace(/\s+/g, " ");
  const result = (status, data) => ({ ok: status < 400, status, data });

  const load = () => { try { return JSON.parse(localStorage.getItem(USERS_KEY)) || []; } catch (e) { return []; } };
  const save = (users) => localStorage.setItem(USERS_KEY, JSON.stringify(users));

  // ---------- password hashing ----------
  const hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");

  async function hashPassword(password, salt) {
    if (window.crypto && crypto.subtle) {                    // PBKDF2, 150,000 rounds
      const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveBits"]);
      const bits = await crypto.subtle.deriveBits(
        { name: "PBKDF2", salt: new TextEncoder().encode(salt), iterations: 150000, hash: "SHA-256" }, key, 256);
      return hex(bits);
    }
    let h = 5381;                                            // very old browsers only: weak fallback
    for (const c of salt + password) h = ((h << 5) + h + c.charCodeAt(0)) >>> 0;
    return "weak-" + h.toString(16);
  }

  const newSalt = () => hex(crypto.getRandomValues(new Uint8Array(16)));

  // ---------- validation (same rules the server will use) ----------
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

  /* Address to latitude/longitude through OpenStreetMap, best effort. Needs internet; on any
     failure the account is still created without coordinates. */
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

  // ---------- sessions ----------
  function startSession(user) {
    localStorage.setItem(SESSION_KEY, JSON.stringify({ user_id: user.user_id, expires: Date.now() + SESSION_HOURS * 3600 * 1000 }));
    return result(200, { role: user.role, name: user.full_name, redirect: "dashboard.html" });
  }

  // Five wrong passwords in a minute pauses logins for the rest of that minute.
  const attempts = [];

  // ---------- the "API" ----------
  window.store = {
    async emailAvailable(email) {
      email = clean(email).toLowerCase();
      if (!EMAIL_RE.test(email)) return result(200, { available: null });
      return result(200, { available: !load().some((u) => u.email === email) });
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

      const users = load();
      if (users.some((u) => u.email === d.email)) {
        return result(409, { error: "That email is already registered.", fields: { email: "That email is already registered. Log in instead." } });
      }
      // The robot proof is spent last, so a typo elsewhere does not waste it.
      if (!HumanCheck.spend(body.captcha_token)) {
        return result(400, { error: "Confirm that you are not a robot.", fields: { captcha: "Confirm that you are not a robot, then try again." } });
      }

      const coords = await geocode(d.address);
      const salt = newSalt();
      const user = {
        user_id: (users.reduce((m, u) => Math.max(m, u.user_id), 0)) + 1,
        role: d.role, full_name: d.full_name, email: d.email, phone: d.phone,
        salt, password_hash: await hashPassword(d.password, salt),
        account_status: "ACTIVE", created_at: new Date().toISOString(),
        profile: d.role === "BUSINESS"
          ? { name: d.business_name, type: d.business_type, address: d.address, ...coords }
          : { name: d.org_name, contact_person: d.contact_person, storage_capacity_kg: Number(d.storage_capacity), address: d.address, ...coords },
      };
      users.push(user);
      save(users);
      const res = startSession(user);
      res.status = 201;
      return res;
    },

    async login({ email, password, captcha_token }) {
      email = clean(email).toLowerCase();
      const fields = {};
      if (!EMAIL_RE.test(email)) fields.email = "Enter the email you registered with.";
      if (!password) fields.password = "Enter your password.";
      if (Object.keys(fields).length) return result(400, { error: "Please fix the highlighted fields.", fields });

      const now = Date.now();
      while (attempts.length && now - attempts[0] > 60000) attempts.shift();
      if (attempts.length >= 5) return result(429, { error: "Too many attempts. Wait a minute and try again." });

      if (!HumanCheck.spend(captcha_token)) {
        return result(400, { error: "Confirm that you are not a robot.", fields: { captcha: "Confirm that you are not a robot, then try again." } });
      }

      const user = load().find((u) => u.email === email);
      const ok = user && (await hashPassword(password, user.salt)) === user.password_hash;
      if (!ok) { attempts.push(now); return result(401, { error: "Wrong email or password." }); }
      if (user.account_status !== "ACTIVE") return result(403, { error: "This account has been deactivated. Contact an administrator." });
      return startSession(user);
    },

    /* The signed-in user, or null. */
    me() {
      try {
        const s = JSON.parse(localStorage.getItem(SESSION_KEY));
        if (!s || s.expires < Date.now()) return null;
        const u = load().find((x) => x.user_id === s.user_id);
        return u && u.account_status === "ACTIVE"
          ? { role: u.role, full_name: u.full_name, email: u.email, phone: u.phone, profile: u.profile }
          : null;
      } catch (e) { return null; }
    },

    logout() { localStorage.removeItem(SESSION_KEY); },
  };
})();
