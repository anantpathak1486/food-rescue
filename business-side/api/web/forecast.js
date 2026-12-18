renderNav("demand_forecast.html");
let chart;
(async function () { try { await loadItems($("item"), true); const first = [...$("item").options].find(o => !o.disabled); if (first) $("item").value = first.value; } catch (e) { msg($("out"), e.message); } })();
$("go").addEventListener("click", async () => {
  msg($("out"), ""); $("go").disabled = true; $("go").textContent = "Working…";
  try {
    const d = await api(`/api/predictions/week?business_id=${BUSINESS_ID}&item_id=${$("item").value}`);
    $("res").hidden = false;
    $("warn").innerHTML = d.warnings.map(w => `<div class="msg warn">${esc(w)}</div>`).join("");
    $("fc").innerHTML = d.forecast.map(f => `<tr><td>${esc(f.date)}</td><td>${esc(f.weekday)}</td><td class="n">${num(f.predicted_demand, 1)}</td></tr>`).join("");
    $("meta").textContent = `Model: ${d.model_version}, trained on sales up to ${d.trained_through}. Uses weekday, month and the last 4 weeks of sales. Generated ${d.generated_at.replace("T", " ").replace("Z", " UTC")}.`;
    const labels = [...d.history.map(h => h.date.slice(5)), ...d.forecast.map(f => f.date.slice(5))];
    const hist = [...d.history.map(h => h.quantity), ...d.forecast.map(() => null)];
    const fc = [...d.history.map((h, i) => i === d.history.length - 1 ? h.quantity : null), ...d.forecast.map(f => f.predicted_demand)];
    if (chart) chart.destroy();
    chart = chartTheme(); new Chart($("chart"), { type: "line", data: { labels, datasets: [
      { label: "Actual sales", data: hist, borderColor: "#b4e436", pointRadius: 2, tension: .2 },
      { label: "Forecast (estimate)", data: fc, borderColor: "#f1eedd", borderDash: [6, 4], pointRadius: 3, tension: .2 }] },
      options: { scales: { y: { beginAtZero: true } } } });
  } catch (e) { $("res").hidden = true; msg($("out"), e.message); }
  $("go").disabled = false; $("go").textContent = "Generate forecast";
});
