export const getAdminKey = () => sessionStorage.getItem("adminKey") || "";
export const setAdminKey = (key) => sessionStorage.setItem("adminKey", key);

export async function adminFetch(path) {
  const key = getAdminKey();
  const res = await fetch(`/api/admin${path}`, {
    headers: key ? { "X-Admin-Key": key } : {},
  });
  if (res.status === 401 || res.status === 403) throw new Error("AUTH");
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

// Backend timestamps are UTC without a timezone suffix
export const fmtTime = (iso) =>
  iso ? new Date(/Z|\+/.test(iso) ? iso : iso + "Z").toLocaleString() : "-";
