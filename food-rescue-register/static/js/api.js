/* Small helper shared by every page: JSON requests with the CSRF header attached. */
window.api = {
  csrf() {
    const m = document.cookie.match(/(?:^|; )csrf_access_token=([^;]*)/);
    return m ? decodeURIComponent(m[1]) : "";
  },

  async call(method, url, body) {
    const opts = { method, credentials: "same-origin", headers: { Accept: "application/json" } };
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    if (method !== "GET") {
      const token = this.csrf();
      if (token) opts.headers["X-CSRF-TOKEN"] = token;
    }
    let res;
    try {
      res = await fetch(url, opts);
    } catch (e) {
      return { ok: false, status: 0, data: { error: "Cannot reach the server. Check that it is running, then try again." } };
    }
    let data = {};
    try { data = await res.json(); } catch (e) { /* empty body */ }
    return { ok: res.ok, status: res.status, data };
  },

  get(url) { return this.call("GET", url); },
  post(url, body) { return this.call("POST", url, body || {}); },
};

/* Show or hide a password field from its toggle button. */
window.wirePasswordToggle = function (button, input) {
  button.addEventListener("click", () => {
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    button.textContent = show ? "Hide" : "Show";
    button.setAttribute("aria-pressed", String(show));
  });
};
