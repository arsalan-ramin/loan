const form = document.getElementById("f");
const out = document.getElementById("out");
const fileInput = document.getElementById("file");
const drop = document.getElementById("drop");
const goBtn = document.getElementById("go");
const instructions = document.getElementById("instructions");

let file = null;

function setFile(f) {
  file = f;
  drop.classList.toggle("has", !!f);
  document.getElementById("dropTitle").textContent = f ? f.name : "Drop a CSV, JSON, or Excel file here";
  document.getElementById("dropHint").textContent = f ? `${(f.size / 1024).toFixed(1)} KB · click to replace` : "or click to browse · header row + optional sample rows";
}

fileInput.addEventListener("change", () => setFile(fileInput.files[0] || null));
["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", (e) => { if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]); });

document.getElementById("chips").addEventListener("click", (e) => {
  const ex = e.target.dataset.ex;
  if (!ex) return;
  instructions.value = [instructions.value.trim(), ex].filter(Boolean).join("\n");
  instructions.focus();
});

async function payload(extra = {}) {
  if (!file) throw new Error("Choose a template file first");
  const d = Object.fromEntries(new FormData(form));
  const isExcel = file.name.toLowerCase().endsWith(".xlsx");
  let content;
  if (isExcel) {
    content = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result.split(",")[1]);
      reader.onerror = () => reject(new Error("Could not read the Excel file"));
      reader.readAsDataURL(file);
    });
  } else {
    content = await file.text();
  }
  return { filename: file.name, content, content_encoding: isExcel ? "base64" : "text", instructions: d.instructions,
           rows: +d.rows || null, seed: d.seed === "" ? null : +d.seed, ...extra };
}

const post = (url, body) =>
  fetch(url, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });

function el(tag, text, cls) {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (cls) e.className = cls;
  return e;
}

function panel(title, tags, cls) {
  const p = el("div", undefined, "panel");
  p.append(el("h3", title));
  const wrap = el("div", undefined, "tags");
  tags.forEach(([text, sub]) => {
    const t = el("span", text, `tag ${cls || ""}`);
    if (sub) t.append(el("small", sub));
    wrap.append(t);
  });
  p.append(wrap);
  return p;
}

async function errorText(r) {
  try {
    const d = (await r.json()).detail;
    return typeof d === "string" ? d : JSON.stringify(d);
  } catch { return "Request failed"; }
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  goBtn.disabled = true;
  goBtn.textContent = "Generating…";
  out.replaceChildren(el("div", "Generating…", "msg info"));
  try {
    const r = await post("/api/generate", await payload());
    if (!r.ok) return out.replaceChildren(el("div", await errorText(r), "msg error"));
    const { rows, columns, applied, ignored, seed } = await r.json();
    out.replaceChildren(panel(`Detected columns · ${rows.length} rows · seed ${seed}`, columns.map((c) => [c.name, c.type])));
    if (applied.length) out.append(panel("Instructions applied", applied.map((a) => [a]), "ok"));
    if (ignored.length) out.append(panel("Not understood (ignored)", ignored.map((a) => [a]), "warn"));

    const t = document.createElement("table");
    const head = t.insertRow();
    columns.forEach((c) => head.append(el("th", c.name)));
    rows.slice(0, 50).forEach((row) => {
      const tr = t.insertRow();
      columns.forEach((c) => (tr.insertCell().textContent = row[c.name]));
    });
    const p = el("div", undefined, "panel");
    p.append(el("h3", `Preview (first ${Math.min(50, rows.length)} rows)`));
    const wrap = el("div", undefined, "tablewrap");
    wrap.append(t);
    p.append(wrap);
    out.append(p);
    out.scrollIntoView({ behavior: "smooth" });
  } catch (err) {
    out.replaceChildren(el("div", err.message, "msg error"));
  } finally {
    goBtn.disabled = false;
    goBtn.textContent = "Generate preview";
  }
});

document.querySelectorAll("button[data-fmt]").forEach((b) =>
  b.addEventListener("click", async () => {
    try {
      const r = await post("/api/export", await payload({ format: b.dataset.fmt }));
      if (!r.ok) return out.replaceChildren(el("div", await errorText(r), "msg error"));
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await r.blob());
      a.download = /filename="(.+)"/.exec(r.headers.get("content-disposition"))[1];
      a.click();
    } catch (err) {
      out.replaceChildren(el("div", err.message, "msg error"));
    }
  })
);
