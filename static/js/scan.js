document.addEventListener("DOMContentLoaded", () => {
  const video = document.getElementById("cameraFeed");
  const canvas = document.getElementById("captureCanvas");
  const startBtn = document.getElementById("startCameraBtn");
  const scanBtn = document.getElementById("scanFrameBtn");
  const resultEl = document.getElementById("scanResult");
  let stream = null;

  if (!video || !canvas || !startBtn || !scanBtn || !resultEl) return;

  startBtn.addEventListener("click", async () => {
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      video.srcObject = stream;
    } catch (err) {
      alert("Unable to access camera. Please allow camera permissions.");
      console.error(err);
    }
  });

  scanBtn.addEventListener("click", async () => {
    if (!stream) {
      alert("Start camera first.");
      return;
    }
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    const ctx = canvas.getContext("2d");
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    const imageData = canvas.toDataURL("image/jpeg", 0.9);

    try {
      const response = await fetch("/scan-realtime", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ image: imageData }),
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.error || "Scan failed.");
      }
      resultEl.classList.remove("d-none");
      resultEl.innerHTML = `
        <div class="fw-semibold">Category: ${data.category}</div>
        <div>Confidence: ${Number(data.confidence).toFixed(2)}</div>
        <div>${data.recommendation}</div>
      `;
    } catch (err) {
      alert(err.message);
    }
  });
});
