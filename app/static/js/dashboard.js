const colors = {
  pending_review: "#f59e0b",
  case_created: "#2563eb",
  assigned: "#2563eb",
  in_progress: "#2563eb",
  under_inspection: "#2563eb",
  revision: "#2563eb",
  closed: "#16a34a",
};

const map = L.map("map");
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "© OpenStreetMap" }).addTo(map);

const bounds = [];
pins.forEach((p) => {
  const marker = L.circleMarker([p.lat, p.lng], {
    radius: 8,
    color: "#fff",
    weight: 2,
    fillColor: colors[p.status] || "#94a3b8",
    fillOpacity: 0.95,
  }).addTo(map);
  marker.bindPopup(`<b>${p.id}</b><br>${p.label}<br>${p.place}<br><a href="/cases/${p.id}">เปิดดูเคส →</a>`);
  bounds.push([p.lat, p.lng]);
});
if (bounds.length) map.fitBounds(bounds, { padding: [30, 30], maxZoom: 15 });
else map.setView([13.1219, 100.9187], 12);

const order = ["low", "medium", "high", "critical"];
const names = { low: "ต่ำ", medium: "ปานกลาง", high: "สูง", critical: "วิกฤต" };
new Chart(document.getElementById("severity"), {
  type: "doughnut",
  data: {
    labels: order.map((k) => names[k]),
    datasets: [{ data: order.map((k) => severity[k] || 0), backgroundColor: ["#22c55e", "#f59e0b", "#ef4444", "#7f1d1d"] }],
  },
  options: { plugins: { legend: { position: "bottom" } }, cutout: "62%" },
});

document.querySelectorAll("form.confirm").forEach((form) => {
  form.addEventListener("submit", (e) => {
    if (!confirm(form.dataset.ask)) e.preventDefault();
  });
});
