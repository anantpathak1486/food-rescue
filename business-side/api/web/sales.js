renderNav("sales_inventory.html");
let asOf = null, parsed = [];
const sel = $("item");

async function refresh() {
  loading($("hist"), "Loading…");
  try {
    const h = await api(`/api/history?business_id=${BUSINESS_ID}&item_id=${sel.value}&days=30`);
    asOf = h.as_of;
    $("hist").innerHTML = `<table><thead><tr><th>Date</th><th class="n">Sold</th><th class="n">Made</th><th class="n">Left over</th></tr></thead><tbody>` +
      (h.rows.length ? h.rows.map(r => `<tr><td>${esc(r.date)}</td><td class="n">${num(r.sold)}</td><td class="n">${num(r.stocked)}</td><td class="n">${num(r.leftover)}</td></tr>`).join("")
        : `<tr><td colspan="4" class="empty">No records yet.</td></tr>`) + `</tbody></table>`;
    if (asOf && !$("sd").value) { $("sd").value = $("td").value = addDays(asOf, 1); }
  } catch (e) { msg($("out"), e.message); }
}
(async function () { try { await loadItems(sel); await refresh(); } catch (e) { msg($("out"), e.message); } })();
sel.addEventListener("change", refresh);

function intVal(id, label) { const v = $(id).value; if (v === "" || !/^\d+$/.test(v)) throw new Error(label + " must be a whole number, 0 or more."); return Number(v); }
$("saleF").addEventListener("submit", async ev => {
  ev.preventDefault();
  try {
    if (!$("sd").value) throw new Error("Choose a date.");
    await api("/api/sales", { method: "POST", body: { business_id: BUSINESS_ID, food_item_id: Number(sel.value), sale_date: $("sd").value, quantity_sold: intVal("sq", "Quantity sold") } });
    msg($("out"), "Sales saved.", "ok"); $("sq").value = ""; refresh();
  } catch (e) { msg($("out"), e.message); }
});
$("stockF").addEventListener("submit", async ev => {
  ev.preventDefault();
  try {
    if (!$("td").value) throw new Error("Choose a date.");
    await api("/api/inventory", { method: "POST", body: { business_id: BUSINESS_ID, food_item_id: Number(sel.value), stock_date: $("td").value, quantity_available: intVal("tq", "Quantity made") } });
    msg($("out"), "Stock saved.", "ok"); $("tq").value = ""; refresh();
  } catch (e) { msg($("out"), e.message); }
});

// CSV: parsed in the browser, checked again on the server
function parseCsv(text) {
  const lines = text.replace(/^\uFEFF/, "").split(/\r?\n/).filter(l => l.trim());
  const head = lines.shift().split(",").map(s => s.trim().toLowerCase());
  const ix = ["item", "date", "quantity"].map(k => head.indexOf(k));
  if (ix.some(i => i < 0)) throw new Error("The first line must contain the columns: item, date, quantity.");
  return lines.map(l => { const c = l.split(",").map(s => s.trim()); const q = c[ix[2]];
    return { item: c[ix[0]], date: c[ix[1]], quantity: /^\d+$/.test(q) ? Number(q) : q }; });
}
$("file").addEventListener("change", async () => {
  parsed = []; $("up").disabled = true; msg($("upOut"), "");
  const f = $("file").files[0]; if (!f) return;
  if (f.size > 2e6) return msg($("upOut"), "File is too large (limit 2 MB).");
  try { parsed = parseCsv(await f.text()); if (!parsed.length) throw new Error("The file has no data rows.");
    if (parsed.length > 5000) throw new Error("Upload at most 5000 rows at a time.");
    msg($("upOut"), `${parsed.length} rows ready to upload.`, "ok"); $("up").disabled = false;
  } catch (e) { parsed = []; msg($("upOut"), e.message); }
});
$("up").addEventListener("click", async () => {
  $("up").disabled = true;
  try {
    const r = await api("/api/sales/bulk", { method: "POST", body: { business_id: BUSINESS_ID, rows: parsed } });
    $("upOut").innerHTML = `<div class="msg ${r.rejected ? "warn" : "ok"}">${r.saved} rows saved, ${r.rejected} rejected.</div>` +
      (r.errors.length ? `<ul>${r.errors.map(e => `<li>Row ${e.row}: ${esc(e.error)}</li>`).join("")}</ul>` : "");
    refresh();
  } catch (e) { msg($("upOut"), e.message); }
});
