renderNav("predicted_surplus.html");
let profile = {}, rowsData = [], current = null;
async function load() {
  const date = $("date").value; if (!date) return msg($("out"), "Choose a date.");
  msg($("out"), ""); $("rows").innerHTML = `<tr><td colspan="6" class="loading">Loading…</td></tr>`;
  try {
    const d = await api(`/api/predictions/surplus-all?business_id=${BUSINESS_ID}&date=${date}`);
    rowsData = d.rows;
    $("rows").innerHTML = rowsData.map((r, i) => r.error
      ? `<tr><td>${esc(r.item)}</td><td colspan="5"><span class="tag grey">${esc(r.error)}</span></td></tr>`
      : `<tr><td>${esc(r.item)}</td><td class="n">${num(r.predicted_demand, 1)}</td>
         <td style="white-space:nowrap"><input class="sm" type="number" min="0" step="1" id="st${i}" value="${r.quantity_available ?? ""}" aria-label="Stock for ${esc(r.item)}"> <button class="sec" data-save="${i}">Save</button></td>
         <td class="n">${num(r.predicted_surplus, 1)}</td><td class="n"><strong>${num(r.suggested_offer_quantity)}</strong></td>
         <td>${r.suggested_offer_quantity > 0 ? `<button data-pub="${i}">Publish offer</button>` : `<span class="est">${r.quantity_available == null ? "Enter stock" : "No surplus"}</span>`}</td></tr>`).join("");
  } catch (e) { $("rows").innerHTML = `<tr><td colspan="6" class="empty">No data.</td></tr>`; msg($("out"), e.message); }
}
(async function () {
  try { const o = await api("/api/business/overview?business_id=" + BUSINESS_ID); if (o.tomorrow_date) $("date").value = o.tomorrow_date; profile = await api("/api/business/profile?business_id=" + BUSINESS_ID); if ($("date").value) load(); }
  catch (e) { msg($("out"), e.message); }
})();
$("go").addEventListener("click", load);
$("rows").addEventListener("click", async ev => {
  const s = ev.target.dataset.save, p = ev.target.dataset.pub;
  if (s !== undefined) {
    const v = $("st" + s).value;
    if (!/^\d+$/.test(v)) return msg($("out"), "Stock must be a whole number, 0 or more.");
    try { await api("/api/inventory", { method: "POST", body: { business_id: BUSINESS_ID, food_item_id: rowsData[s].item_id, stock_date: $("date").value, quantity_available: Number(v) } }); await load(); msg($("out"), "Stock saved.", "ok"); }
    catch (e) { msg($("out"), e.message); }
  }
  if (p !== undefined) {
    current = rowsData[p]; $("dt").textContent = `Publish offer: ${current.item}`; $("dq").value = current.suggested_offer_quantity; $("dq").max = current.quantity_available;
    $("ds").value = profile.pickup_start || "18:00"; $("de").value = profile.pickup_end || "20:00"; msg($("dOut"), ""); $("dlg").showModal();
  }
});
$("dx").addEventListener("click", () => $("dlg").close());
$("pf").addEventListener("submit", async ev => {
  ev.preventDefault(); const q = $("dq").value;
  if (!/^\d+$/.test(q) || Number(q) < 1) return msg($("dOut"), "Quantity must be a whole number, 1 or more.");
  if ($("ds").value >= $("de").value) return msg($("dOut"), "Pickup must end after it starts.");
  $("dgo").disabled = true;
  try {
    await api("/api/offers", { method: "POST", body: { business_id: BUSINESS_ID, food_item_id: current.item_id, date: $("date").value, quantity: Number(q), pickup_start: $("ds").value, pickup_end: $("de").value } });
    $("dlg").close(); msg($("out"), `Offer published: ${q} × ${current.item}. NGOs can now see it.`, "ok");
  } catch (e) { msg($("dOut"), e.message); }
  $("dgo").disabled = false;
});
