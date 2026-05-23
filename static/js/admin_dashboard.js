document.addEventListener("DOMContentLoaded", async () => {
  const wasteEl = document.getElementById("adminWastePie");
  const uploadEl = document.getElementById("adminUploadLine");
  const engageEl = document.getElementById("adminEngagementBar");
  if (!wasteEl || !uploadEl || !engageEl) return;

  try {
    const res = await fetch("/admin/analytics/data");
    const data = await res.json();
    const dist = data.waste_distribution || {};
    const uploads = data.upload_trends || {};
    const engagement = data.engagement_trends || {};

    new Chart(wasteEl, { type: "pie", data: { labels: Object.keys(dist), datasets: [{ data: Object.values(dist) }] } });
    new Chart(uploadEl, {
      type: "line",
      data: { labels: Object.keys(uploads), datasets: [{ label: "Uploads", data: Object.values(uploads), borderColor: "#118a56", fill: false }] },
      options: { scales: { y: { beginAtZero: true } } },
    });
    new Chart(engageEl, {
      type: "bar",
      data: { labels: Object.keys(engagement), datasets: [{ label: "Active Users", data: Object.values(engagement), backgroundColor: "rgba(17,138,86,0.7)" }] },
      options: { scales: { y: { beginAtZero: true } } },
    });
  } catch (err) {
    console.error("Failed to load admin analytics", err);
  }
});
