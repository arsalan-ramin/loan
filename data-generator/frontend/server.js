// Zero-dependency Node server: serves static UI and proxies /api to the Python backend.
const http = require("http");
const fs = require("fs");
const path = require("path");

const PORT = process.env.PORT || 3000;
const BACKEND = process.env.BACKEND_URL || "http://127.0.0.1:8000";
const PUBLIC = path.join(__dirname, "public");
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css" };

http.createServer(async (req, res) => {
  if (req.url.startsWith("/api/")) {
    const chunks = [];
    for await (const c of req) chunks.push(c);
    try {
      const r = await fetch(BACKEND + req.url, {
        method: req.method,
        headers: { "content-type": "application/json" },
        body: ["GET", "HEAD"].includes(req.method) ? undefined : Buffer.concat(chunks),
      });
      const headers = {};
      for (const h of ["content-type", "content-disposition"]) if (r.headers.get(h)) headers[h] = r.headers.get(h);
      res.writeHead(r.status, headers).end(Buffer.from(await r.arrayBuffer()));
    } catch {
      res.writeHead(502).end("Backend unavailable");
    }
    return;
  }
  const rel = req.url === "/" ? "index.html" : decodeURIComponent(req.url.split("?")[0]);
  const file = path.join(PUBLIC, path.normalize(rel));
  if (!file.startsWith(PUBLIC) || !fs.existsSync(file)) return res.writeHead(404).end("Not found");
  res.writeHead(200, { "content-type": TYPES[path.extname(file)] || "application/octet-stream" });
  fs.createReadStream(file).pipe(res);
}).listen(PORT, () => console.log(`Frontend on http://localhost:${PORT} -> ${BACKEND}`));
