const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

export async function checkHealth() {
  const res = await fetch(`${API_BASE}/api/health/`);
  if (!res.ok) {
    throw new Error("Backend health check failed");
  }
  return res.json();
}

export async function analyzeRoutes(payload) {
  const res = await fetch(`${API_BASE}/api/routes/analyze/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detailMsg = data.details
      ? Object.entries(data.details)
          .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`)
          .join(" | ")
      : "";
    throw new Error(detailMsg || data.error || `Request failed (${res.status})`);
  }
  return data;
}
