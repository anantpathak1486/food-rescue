renderNav("business_overview.html");
(async function () {
  try {
    const d = await api("/api/business/overview?business_id=" + BUSINESS_ID);
    if (!d.as_of) { $("asof").textContent = "No sales recorded yet."; $("kpis").innerHTML = `<div class="card empty" style="grid-column:1/-1">Add your first sales on the <a href="sales_inventory.html">Sales &amp; Inventory</a> page.</div>`; return; }
    $("asof").textContent = `Latest sales date: ${d.as_of}. Forecast for ${d.tomorrow_date}.`;
    const k = d.kpis, change = k.sold_previous_7_days ? Math.round((k.sold_last_7_days - k.sold_previous_7_days) * 100 / k.sold_previous_7_days) : null;
    $("kpis").innerHTML = [
      [num(k.items_tracked), "items tracked", ""],
      [num(k.sold_last_7_days), "items sold, last 7 days", change === null ? "" : `${change >= 0 ? "+" : ""}${change}% vs the 7 days before`],
      [num(k.predicted_surplus_tomorrow), "predicted surplus tomorrow", "only items with stock entered"],
      [num(k.open_offers), "open donation offers", ""]].map(([v, l, s]) => `<div class="card kpi"><div class="v">${esc(v)}</div><div class="l">${l}</div><div class="d">${esc(s)}</div></div>`).join("");
    chartTheme(); new Chart($("chart"), { type: "line", data: { labels: d.daily_totals.map(x => x.date.slice(5)),
      datasets: [{ label: "Items sold", data: d.daily_totals.map(x => x.quantity), borderColor: "#b4e436", backgroundColor: "rgba(180,228,54,.14)", fill: true, tension: .25, pointRadius: 2 }] },
      options: { plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true } } } });
    $("tom").innerHTML = d.tomorrow.length ? d.tomorrow.map(r => `<tr><td>${esc(r.item)}</td><td class="n">${num(r.predicted_demand, 1)}</td><td class="n">${num(r.quantity_available)}</td><td class="n">${num(r.predicted_surplus, 1)}</td></tr>`).join("")
      : `<tr><td colspan="4" class="empty">No forecasts available.</td></tr>`;
  } catch (e) { msg($("err"), e.message); $("asof").textContent = ""; }
})();
