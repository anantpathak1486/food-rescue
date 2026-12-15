(() => {
  const $ = (sel, root = document) => root.querySelector(sel);
  const form = $("#register-form");
  const steps = { 1: $("#step-1"), 2: $("#step-2") };
  const banner = $("#form-banner");
  const human = HumanCheck($("#human"));

  const STEP1_FIELDS = ["role", "full_name", "email", "phone", "password"];
  const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/;
  const PHONE_RE = /^\+?[0-9][0-9 ()\-]{8,18}[0-9]$/;

  let step = 1;
  let emailTaken = false;
  let emailTimer = null;

  // ---------- helpers ----------
  const role = () => (form.elements.role.value || "");
  const val = (name) => (form.elements[name]?.value || "").trim();

  function fieldEl(name) {
    return name === "role" ? form.querySelector('input[name="role"]') : form.elements[name];
  }

  function setError(name, message, html) {
    const slot = $("#err-" + name);
    const el = fieldEl(name);
    if (slot) { if (html) slot.innerHTML = message || ""; else slot.textContent = message || ""; }
    if (el && el.type !== "radio") el.setAttribute("aria-invalid", message ? "true" : "false");
  }

  function clearErrors(names) { names.forEach((n) => setError(n, "")); }

  function showBanner(text, ok = false) {
    banner.textContent = text || "";
    banner.hidden = !text;
    banner.classList.toggle("ok", ok);
  }

  function focusFirstError(names) {
    for (const n of names) {
      const slot = $("#err-" + n);
      if (slot && slot.textContent) {
        (n === "captcha" ? human.focus() : fieldEl(n)?.focus());
        return;
      }
    }
  }

  // ---------- steps ----------
  function setStep(n) {
    step = n;
    steps[1].hidden = n !== 1;
    steps[2].hidden = n !== 2;
    document.querySelectorAll("#progress li").forEach((li) => {
      const s = Number(li.dataset.step);
      if (s === n) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
      li.classList.toggle("done", s < n);
    });
    showBanner("");
    window.scrollTo({ top: 0, behavior: "smooth" });
    const heading = steps[n].querySelector(".visually-hidden");
    if (heading) { heading.tabIndex = -1; heading.focus({ preventScroll: true }); }
  }

  /* Step 2 shows the fields for the chosen role and switches the other set off,
     so hidden fields are neither validated nor submitted. */
  function applyRole() {
    const r = role();
    const business = $("#fs-business"), ngo = $("#fs-ngo");
    business.hidden = r !== "BUSINESS"; business.disabled = r !== "BUSINESS";
    ngo.hidden = r !== "NGO";           ngo.disabled = r !== "NGO";
    $("#progress-2").textContent = r === "BUSINESS" ? "About your business" : r === "NGO" ? "About your organisation" : "Your details";
    $("#address-label").textContent = r === "BUSINESS" ? "Business address" : r === "NGO" ? "Organisation address" : "Address";
  }

  // ---------- validation (the server checks everything again) ----------
  function passwordProblem(pw) {
    if (pw.length < 8) return "Use at least 8 characters.";
    if (pw.length > 128) return "Use 128 characters or fewer.";
    if (!/[A-Za-z]/.test(pw) || !/\d/.test(pw)) return "Include at least one letter and one number.";
    return "";
  }

  function validateStep1() {
    clearErrors(STEP1_FIELDS);
    const errs = {};
    if (!role()) errs.role = "Choose Food business or NGO / shelter.";
    if (val("full_name").length < 2) errs.full_name = "Enter your full name.";
    if (!EMAIL_RE.test(val("email"))) errs.email = "Enter a valid email address, like name@example.com.";
    else if (emailTaken) errs.email = 'That email is already registered. <a href="login.html">Log in instead</a>.';
    if (!PHONE_RE.test(val("phone"))) errs.phone = "Enter a phone number with 10 to 15 digits.";
    const pw = form.elements.password.value;
    if (passwordProblem(pw)) errs.password = passwordProblem(pw);
    Object.entries(errs).forEach(([k, v]) => setError(k, v, k === "email"));
    const first = STEP1_FIELDS.find((k) => errs[k]);
    if (first) fieldEl(first).focus();
    return !first;
  }

  function validateStep2() {
    const names = ["business_name", "business_type", "org_name", "contact_person", "storage_capacity", "address", "captcha"];
    clearErrors(names);
    human.setError("");
    const errs = {};
    if (role() === "BUSINESS") {
      if (val("business_name").length < 2) errs.business_name = "Enter the name of your business.";
      if (!val("business_type")) errs.business_type = "Choose the type that fits best.";
    } else {
      if (val("org_name").length < 2) errs.org_name = "Enter the name of your organisation.";
      if (val("contact_person").length < 2) errs.contact_person = "Enter the name of the contact person.";
      const cap = Number(val("storage_capacity"));
      if (!(cap > 0 && cap <= 1000000)) errs.storage_capacity = "Enter how many kilograms you can store, like 250.";
    }
    if (val("address").length < 8) errs.address = "Enter the full street address, including the city.";
    if (!human.token) errs.captcha = "Tick “I’m not a robot” to continue.";
    Object.entries(errs).forEach(([k, v]) => (k === "captcha" ? human.setError(v) : setError(k, v)));
    const order = ["business_name", "business_type", "org_name", "contact_person", "storage_capacity", "address", "captcha"];
    const first = order.find((k) => errs[k]);
    if (first) (first === "captcha" ? human.focus() : fieldEl(first).focus());
    return !first;
  }

  // ---------- password strength ----------
  function strengthOf(pw) {
    if (!pw) return { level: 0, text: "" };
    let score = 0;
    if (pw.length >= 8) score++;
    if (pw.length >= 12) score++;
    if (/[a-z]/.test(pw) && /[A-Z]/.test(pw)) score++;
    if (/\d/.test(pw) && /[^A-Za-z0-9]/.test(pw)) score++;
    if (pw.length < 8) return { level: 1, text: "Too short" };
    const level = Math.max(1, score);
    return { level, text: ["", "Weak", "Fair", "Good", "Strong"][level] };
  }

  // ---------- events ----------
  form.addEventListener("change", (e) => {
    if (e.target.name === "role") {
      setError("role", "");
      applyRole();
    }
  });

  // An error clears as soon as the person edits that field.
  form.addEventListener("input", (e) => {
    const n = e.target.name;
    if (n && n !== "email" && n !== "website" && n !== "role") setError(n, "");
  });

  form.elements.password.addEventListener("input", (e) => {
    const s = strengthOf(e.target.value);
    $("#strength").dataset.level = String(s.level);
    $("#strength-label").textContent = s.text;
  });
  wirePasswordToggle($("#toggle-pw"), form.elements.password);

  // Live check that the email is not already registered.
  const emailInput = form.elements.email;
  function checkEmail() {
    clearTimeout(emailTimer);
    const email = val("email");
    emailTaken = false;
    if (!EMAIL_RE.test(email)) return;
    emailTimer = setTimeout(async () => {
      const res = await store.emailAvailable(email);
      if (val("email") !== email) return;   // typed more since
      if (res.ok && res.data.available === false) {
        emailTaken = true;
        setError("email", 'That email is already registered. <a href="login.html">Log in instead</a>.', true);
      } else if ($("#err-email").textContent.includes("already registered")) {
        setError("email", "");
      }
    }, 450);
  }
  emailInput.addEventListener("input", () => { setError("email", ""); checkEmail(); });
  emailInput.addEventListener("blur", checkEmail);

  $("#to-step-2").addEventListener("click", () => {
    if (!validateStep1()) return;
    applyRole();
    setStep(2);
    const firstField = role() === "BUSINESS" ? "business_name" : "org_name";
    form.elements[firstField].focus({ preventScroll: true });
  });

  $("#back-to-1").addEventListener("click", () => setStep(1));

  // Pressing Enter on step 1 moves on instead of submitting.
  steps[1].addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.target.tagName !== "BUTTON") { e.preventDefault(); $("#to-step-2").click(); }
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (step === 1) { $("#to-step-2").click(); return; }
    if (!validateStep2()) return;

    const btn = $("#submit-btn");
    btn.disabled = true; btn.setAttribute("aria-busy", "true");
    $("#submit-label").textContent = "Creating account…";
    showBanner("");

    const body = {
      role: role(),
      full_name: val("full_name"), email: val("email"), phone: val("phone"),
      password: form.elements.password.value,
      address: val("address"),
      website: val("website"),                       // honeypot, normally empty
      captcha_token: human.token,
    };
    if (role() === "BUSINESS") {
      body.business_name = val("business_name");
      body.business_type = val("business_type");
    } else {
      body.org_name = val("org_name");
      body.contact_person = val("contact_person");
      body.storage_capacity = val("storage_capacity");
    }

    const res = await store.register(body);

    if (res.ok) {
      showBanner("Account created. Taking you to your home page…", true);
      $("#submit-label").textContent = "Account created";
      setTimeout(() => { window.location.href = res.data.redirect; }, 700);
      return;
    }

    // Failed: the robot proof is single-use, so the person ticks the box again.
    human.reset();
    btn.disabled = false; btn.removeAttribute("aria-busy");
    $("#submit-label").textContent = "Create account";

    const fields = res.data.fields || {};
    const names = Object.keys(fields);
    if (!names.length) { showBanner(res.data.error || "Something went wrong. Try again."); return; }

    names.forEach((k) => {
      if (k === "captcha") human.setError(fields[k]);
      else setError(k, fields[k], k === "email");
    });
    if (names.some((k) => STEP1_FIELDS.includes(k))) setStep(1);
    showBanner(res.data.error || "Please fix the highlighted fields.");
    focusFirstError([...STEP1_FIELDS, "business_name", "business_type", "org_name", "contact_person", "storage_capacity", "address", "captcha"]);
  });

  // ---------- start ----------
  if (store.me()) { location.replace("dashboard.html"); return; }
  const preset = new URLSearchParams(location.search).get("role");
  if (preset) {
    const wanted = { business: "BUSINESS", ngo: "NGO" }[preset.toLowerCase()];
    const radio = wanted && form.querySelector(`input[name="role"][value="${wanted}"]`);
    if (radio) radio.checked = true;
  }
  applyRole();
})();
