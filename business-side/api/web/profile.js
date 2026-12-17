renderNav("business_profile.html");
let current = {};
(async function () {
  try {
    current = await api("/api/business/profile?business_id=" + BUSINESS_ID);
    $("name").value = current.name || ""; $("address").value = current.address || ""; $("phone").value = current.phone || "";
    $("ps").value = current.pickup_start || ""; $("pe").value = current.pickup_end || "";
    if (current.business_type && ![...$("type").options].some(o => o.value === current.business_type)) $("type").add(new Option(current.business_type));
    $("type").value = current.business_type || "Other";
    $("coords").textContent = current.latitude != null ? `${current.latitude.toFixed(4)}, ${current.longitude.toFixed(4)}` : "not set";
  } catch (e) { msg($("out"), e.message); }
})();
$("f").addEventListener("submit", async ev => {
  ev.preventDefault();
  if (!$("name").value.trim()) return msg($("out"), "Business name is required.");
  if (!$("ps").value || !$("pe").value || $("ps").value >= $("pe").value) return msg($("out"), "The pickup window must end after it starts.");
  $("save").disabled = true;
  try {
    await api("/api/business/profile", { method: "PUT", body: { business_id: BUSINESS_ID, name: $("name").value, business_type: $("type").value,
      address: $("address").value, phone: $("phone").value, pickup_start: $("ps").value, pickup_end: $("pe").value } });
    msg($("out"), "Profile saved.", "ok");
  } catch (e) { msg($("out"), e.message); }
  $("save").disabled = false;
});
