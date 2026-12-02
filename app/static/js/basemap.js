function addBaseLayers(map) {
  const street = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "© OpenStreetMap",
  });
  const satellite = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {
    maxZoom: 19,
    attribution: "Imagery © Esri",
  });
  street.addTo(map);
  L.control.layers({ "แผนที่": street, "ดาวเทียม": satellite }).addTo(map);
  setTimeout(() => map.invalidateSize(), 200);
}
