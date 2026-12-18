// Shared helper for Member 1's pages. Member 3 owns the final shared layout and login; this file is compatible with it
// (token in localStorage, 401 -> login page). Replace renderNav() with the shared header when it exists.
const API_BASE = "";   // "" = same server as the page. For Vercel + Render use e.g. "https://your-api.onrender.com"

function store(k, v) { try { return v === undefined ? localStorage.getItem(k) : localStorage.setItem(k, v); } catch (e) { return null; } }
const BUSINESS_ID = Number(store("business_id") || 1);   // demo business; replaced by the logged-in user's business later

async function api(path, opts = {}) {
  const headers = { "Content-Type": "application/json" };
  const token = store("token"); if (token) headers.Authorization = "Bearer " + token;
  let res;
  try { res = await fetch(API_BASE + path, { method: opts.method || "GET", headers, body: opts.body ? JSON.stringify(opts.body) : undefined }); }
  catch (e) { throw new Error("Cannot reach the server. Check that the API is running and try again."); }
  if (res.status === 401) { location.href = "login.html"; throw new Error("Please log in again."); }
  if (res.status === 403) { location.href = "business_overview.html"; throw new Error("You do not have access to that page."); }
  let data = null; try { data = await res.json(); } catch (e) {}
  if (!res.ok) throw new Error((data && data.error) || ("Request failed (" + res.status + ")."));
  return data;
}

const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = (v, d = 0) => (v === null || v === undefined) ? "–" : Number(v).toLocaleString("en-IN", { maximumFractionDigits: d });
const $ = id => document.getElementById(id);
function msg(el, text, kind = "err") { el.innerHTML = text ? `<div class="msg ${kind}" role="${kind === "err" ? "alert" : "status"}">${esc(text)}</div>` : ""; }
function loading(el, text = "Loading…") { el.innerHTML = `<p class="loading">${esc(text)}</p>`; }
function addDays(iso, n) { const d = new Date(iso + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); }

function renderNav(active) {
  const links = [["business_overview.html", "Overview"], ["sales_inventory.html", "Sales & Inventory"], ["demand_forecast.html", "Demand Forecast"],
                 ["predicted_surplus.html", "Predicted Surplus"], ["offers_pickups.html", "Offers & Pickups"], ["business_profile.html", "Profile"]];
  document.body.insertAdjacentHTML("afterbegin",
    `<header class="nav"><a class="brand" href="index.html"><img src="logo-mark.png" alt=""><span>SUR<b>+CONNECT</b></span></a>` +
    links.map(([h, t]) => `<a class="link ${h === active ? "active" : ""}" href="${h}">${t}</a>`).join("") + `</header>`);
}
async function loadItems(select, onlyForecastable = false) {
  const items = await api("/api/items?business_id=" + BUSINESS_ID);
  select.innerHTML = items.map(i => `<option value="${i.id}" ${onlyForecastable && !i.forecastable ? "disabled" : ""}>${esc(i.name)}${onlyForecastable && !i.forecastable ? " (no model)" : ""}</option>`).join("");
  return items;
}

// Chart.js defaults for the dark SUR+CONNECT theme (used by the pages that draw charts)
function chartTheme() { if (window.Chart) { Chart.defaults.color = "#8d988f"; Chart.defaults.borderColor = "rgba(241,238,221,.10)"; } }
