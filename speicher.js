// Bewahrt Portfolio, Chart-Zeichnungen und die eigenen Listen in der App auf diesem Gerät auf. Es wird nirgendwohin geschickt.
addEventListener("message", e => {
  if (!/^https:\/\/(halvora|readthecycle)[a-z0-9-]*\.streamlit\.app$/.test(e.origin)) return;
  const [what, act] = String(e.data?.halvora).split("-"), KEY = {portfolio: "halvora-portfolio", chart: "halvora-chart-2", listen: "halvora-listen"}[what], read = t => { try { return JSON.parse(t) || {}; } catch (x) { return {}; } };
  if (!KEY) return;
  let old = null; try { old = localStorage.getItem(KEY); } catch (x) {}
  if (act === "get") e.source.postMessage({halvora: what + "-data", data: old}, e.origin);
  if (act !== "set" || typeof e.data.data !== "string") return;
  const now = read(e.data.data);
  if ((Array.isArray(now.tx) || now.draws || what === "listen" && now.changed) && (now.changed || 0) >= (read(old).changed || 0)) try { localStorage.setItem(KEY, e.data.data); } catch (x) {}
});
