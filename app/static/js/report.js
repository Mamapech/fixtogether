const imageInput = document.getElementById("image");
const preview = document.getElementById("preview");
const dropText = document.getElementById("drop-text");
const sampleInput = document.getElementById("sample");
const aiBody = document.getElementById("ai-body");
const aiModel = document.getElementById("ai-model");
const aiHeat = document.getElementById("ai-heat");
const latInput = document.getElementById("lat");
const lngInput = document.getElementById("lng");
const coords = document.getElementById("coords");

const map = L.map("map").setView([+latInput.value, +lngInput.value], 15);
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: "© OpenStreetMap",
}).addTo(map);
const pin = L.marker([+latInput.value, +lngInput.value], { draggable: true }).addTo(map);

function setPoint(lat, lng, move) {
  latInput.value = lat.toFixed(6);
  lngInput.value = lng.toFixed(6);
  coords.textContent = `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
  pin.setLatLng([lat, lng]);
  if (move) map.setView([lat, lng], 17);
}

setPoint(+latInput.value, +lngInput.value);
pin.on("dragend", () => {
  const p = pin.getLatLng();
  setPoint(p.lat, p.lng);
});
map.on("click", (e) => setPoint(e.latlng.lat, e.latlng.lng));

document.getElementById("gps").addEventListener("click", () => {
  if (!navigator.geolocation) return alert("อุปกรณ์นี้ไม่รองรับ GPS");
  navigator.geolocation.getCurrentPosition(
    (pos) => setPoint(pos.coords.latitude, pos.coords.longitude, true),
    () => alert("ดึงตำแหน่งไม่ได้ ลองเปิดสิทธิ์ Location หรือปักหมุดบนแผนที่แทน"),
    { enableHighAccuracy: true, timeout: 10000 }
  );
});

function showPreview(src) {
  preview.src = src;
  preview.hidden = false;
  dropText.hidden = true;
}

const pct = (v) => `${(v * 100).toFixed(1)}%`;
const baht = (v) => `฿${Math.round(v).toLocaleString("th-TH")}`;

async function analyze(blob) {
  aiBody.innerHTML = "กำลังวิเคราะห์...";
  aiHeat.hidden = true;
  const data = new FormData();
  data.append("image", blob, "photo.jpg");
  try {
    const res = await fetch("/api/analyze", { method: "POST", body: data });
    const r = await res.json();
    if (!res.ok) {
      aiBody.innerHTML = `<span class="warn">${r.error}</span><br><small>ส่งเรื่องได้ตามปกติ เจ้าหน้าที่จะสั่งประเมินภายหลัง</small>`;
      return;
    }
    aiModel.textContent = r.model_version;
    const badge = r.is_damaged ? `<span class="tag bad">เสียหาย</span>` : `<span class="tag good">ไม่เสียหาย</span>`;
    aiBody.innerHTML = `
      <div class="ai-grid">
        <span>ผล</span><b>${badge}</b>
        <span>ประเภท</span><b>${r.damage_label}</b>
        <span>ความรุนแรง</span><b>${r.severity_label}</b>
        <span>งบประมาณประเมิน</span><b>${r.is_damaged ? baht(r.estimated_budget) : "-"}</b>
        <span>ระยะเวลาซ่อม</span><b>${r.is_damaged ? r.estimated_days + " วัน" : "-"}</b>
        <span>ความมั่นใจ</span><b>${pct(r.confidence)}</b>
      </div>
      <p class="desc">${r.description}</p>
      ${r.needs_review ? '<p class="warn small">ความมั่นใจต่ำกว่าเกณฑ์ เจ้าหน้าที่จะตรวจสอบซ้ำ</p>' : ""}`;
    if (r.heatmap) {
      aiHeat.src = r.heatmap;
      aiHeat.hidden = false;
    }
  } catch (err) {
    aiBody.textContent = "เชื่อมต่อ AI ไม่ได้ ลองใหม่อีกครั้ง";
  }
}

imageInput.addEventListener("change", () => {
  const file = imageInput.files[0];
  if (!file) return;
  sampleInput.value = "";
  showPreview(URL.createObjectURL(file));
  analyze(file);
});

document.querySelectorAll("[data-sample]").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const url = `/static/samples/${btn.dataset.sample}.jpg`;
    imageInput.value = "";
    sampleInput.value = btn.dataset.sample;
    showPreview(url);
    const blob = await fetch(url).then((r) => r.blob());
    analyze(blob);
  });
});

const recordBtn = document.getElementById("record");
const recordStatus = document.getElementById("record-status");
const voiceInput = document.getElementById("voice");
const voicePreview = document.getElementById("voice-preview");
let recorder = null;

recordBtn.addEventListener("click", async () => {
  if (recorder && recorder.state === "recording") {
    recorder.stop();
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const chunks = [];
    recorder = new MediaRecorder(stream);
    recorder.ondataavailable = (e) => chunks.push(e.data);
    recorder.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
      const file = new File([blob], "voice.webm", { type: blob.type });
      const box = new DataTransfer();
      box.items.add(file);
      voiceInput.files = box.files;
      voicePreview.src = URL.createObjectURL(blob);
      voicePreview.hidden = false;
      recordBtn.textContent = "● อัดใหม่";
      recordStatus.textContent = "แนบเสียงแล้ว";
    };
    recorder.start();
    recordBtn.textContent = "■ หยุดอัด";
    recordStatus.textContent = "กำลังอัดเสียง...";
  } catch (err) {
    recordStatus.textContent = "เปิดไมโครโฟนไม่ได้";
  }
});

document.getElementById("report-form").addEventListener("submit", (e) => {
  if (!imageInput.files.length && !sampleInput.value) {
    e.preventDefault();
    alert("กรุณาแนบภาพถ่ายความเสียหาย");
    return;
  }
  const btn = document.getElementById("send");
  btn.disabled = true;
  btn.textContent = "กำลังส่ง...";
});
