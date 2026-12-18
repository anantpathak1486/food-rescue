(() => {
  const u = store.me();
  if (!u) { location.replace("login.html?next=dashboard.html"); return; }
/* frin-connector */
  if (u.role === "BUSINESS" && store.appUrl && store.appUrl()) { location.replace(store.appUrl()); return; }
  const p = u.profile || {};
  const roleName = { BUSINESS: "food business", NGO: "NGO or shelter" }[u.role];
  const page = { BUSINESS: "Business Overview", NGO: "NGO Overview" }[u.role];

  document.getElementById("welcome").textContent = "Welcome, " + u.full_name.split(" ")[0];
  document.getElementById("lead").textContent =
    "You are signed in as a " + roleName + ". This is a placeholder for the " + page + " page.";
  if (p.latitude == null) document.getElementById("geo-banner").hidden = false;

  const rows = [["Name", u.full_name], ["Email", u.email], ["Phone", u.phone]];
  if (u.role === "BUSINESS") rows.push(["Business", p.name], ["Type", p.type], ["Address", p.address]);
  if (u.role === "NGO") rows.push(["Organisation", p.name], ["Contact person", p.contact_person],
                                   ["Storage capacity", p.storage_capacity_kg + " kg"], ["Address", p.address]);
  const dl = document.getElementById("facts");
  rows.forEach(([k, v]) => {
    const div = document.createElement("div");
    const dt = document.createElement("dt"); dt.textContent = k;
    const dd = document.createElement("dd"); dd.textContent = v;
    div.append(dt, dd); dl.append(div);
  });

  document.getElementById("logout").addEventListener("click", () => {
    store.logout();
    location.href = "register.html";
  });
})();
