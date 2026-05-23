document.addEventListener("DOMContentLoaded", async () => {
  const pieEl = document.getElementById("wastePieChart");
  const lineEl = document.getElementById("weeklyLineChart");
  if (!pieEl || !lineEl) return;

  try {
    const res = await fetch("/analytics/user");
    const data = await res.json();
    const distribution = data.distribution || {};
    const weekly = data.weekly_activity || {};

    new Chart(pieEl, {
      type: "pie",
      data: {
        labels: Object.keys(distribution),
        datasets: [{ data: Object.values(distribution) }],
      },
      options: {
        plugins: { legend: { position: "bottom" } },
      },
    });

    new Chart(lineEl, {
      type: "line",
      data: {
        labels: Object.keys(weekly),
        datasets: [
          {
            label: "Uploads",
            data: Object.values(weekly),
            borderColor: "#118a56",
            backgroundColor: "rgba(17,138,86,0.12)",
            fill: true,
            tension: 0.3,
          },
        ],
      },
      options: {
        scales: {
          y: { beginAtZero: true, ticks: { precision: 0 } },
        },
      },
    });
  } catch (err) {
    console.error("Failed to load analytics:", err);
  }
});
