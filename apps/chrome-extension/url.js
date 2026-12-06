export function videoId(value) {
  try {
    const u = new URL(value);
    if (!["https:", "http:"].includes(u.protocol) || !["youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"].includes(u.hostname)) return null;
    const p = u.pathname.split("/").filter(Boolean);
    const id = u.hostname === "youtu.be" ? p[0] : u.pathname === "/watch" ? u.searchParams.get("v") : ["shorts", "embed", "live"].includes(p[0]) ? p[1] : null;
    return /^[A-Za-z0-9_-]{11}$/.test(id || "") ? id : null;
  } catch { return null; }
}
