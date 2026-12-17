renderNav("offers_pickups.html");
const TAG = { available: "", reserved: "warn", collected: "", expired: "grey", cancelled: "grey" };
function tab(n) { [1, 2].forEach(i => { $("p" + i).hidden = i !== n; $("t" + i).setAttribute("aria-selected", i === n); }); }
$("t1").onclick = () => tab(1); $("t2").onclick = () => tab(2);
async function load() {
  try {
    const o = await api("/api/offers?business_id=" + BUSINESS_ID);
    $("offers").innerHTML = o.length ? o.map(x => `<tr><td>${esc(x.offer_date)}</td><td>${esc(x.item)}</td><td class="n">${num(x.quantity_offered)}</td><td class="n">${num(x.quantity_reserved)}</td>
      <td>${esc(x.pickup_start)}–${esc(x.pickup_end)}</td><td><span class="tag ${TAG[x.status] || ""}">${esc(x.status)}</span></td>
      <td>${x.status === "available" && x.quantity_reserved === 0 ? `<button class="danger" data-c="${x.id}">Cancel</button>` : ""}</td></tr>`).join("")
      : `<tr><td colspan="7" class="empty">No offers yet. Publish one from <a href="predicted_surplus.html">Predicted Surplus</a>.</td></tr>`;
  } catch (e) { msg($("out"), e.message); }
  try {
    const p = await api("/api/pickups?business_id=" + BUSINESS_ID);
    $("pickups").innerHTML = p.length ? p.map(x => `<tr><td>${esc(x.date)}</td><td>${esc(x.item)}</td><td>${esc(x.ngo)}</td><td class="n">${num(x.quantity)}</td><td>${esc(x.window)}</td><td><span class="tag">${esc(x.status)}</span></td></tr>`).join("")
      : `<tr><td colspan="6" class="empty">No pickups yet. They appear here once an NGO reserves one of your offers.</td></tr>`;
  } catch (e) { $("pickups").innerHTML = `<tr><td colspan="6" class="empty">Pickups are not available yet.</td></tr>`; }
}
$("offers").addEventListener("click", async ev => {
  const id = ev.target.dataset.c; if (!id || !confirm("Cancel this offer? NGOs will no longer see it.")) return;
  try { await api(`/api/offers/${id}/cancel`, { method: "POST" }); msg($("out"), "Offer cancelled.", "ok"); load(); } catch (e) { msg($("out"), e.message); }
});
load();
