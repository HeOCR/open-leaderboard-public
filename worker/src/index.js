import * as L from "./limits.js";
import { Refused, checkForm, checkZip } from "./checks.js";
import { formPage, resultPage } from "./pages.js";
export { Limiter } from "./limiter.js";

const JSON_HEADERS = { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" };
const json = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: JSON_HEADERS });
const html = (body, status = 200) => new Response(body, { status, headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store", "x-content-type-options": "nosniff", "referrer-policy": "no-referrer",
  "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'" } });
const hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");

async function ipHash(env, ip) {
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(env.IP_SALT), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return hex(await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(ip || "unknown"))).slice(0, 16);
}
const limiter = (env, op, ip) => env.LIMITER.get(env.LIMITER.idFromName("global")).fetch("https://limiter/", { method: "POST", body: JSON.stringify({ op, ip }) }).then((r) => r.json());
const gateOk = (env, url, request) => !env.GATE_KEY || url.searchParams.get("k") === env.GATE_KEY || request.headers.get("x-gate-key") === env.GATE_KEY;
const safeEq = (a, b) => { if (!a || !b || a.length !== b.length) return false; let d = 0; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i); return d === 0; };
const TOKEN = /^[0-9a-f]{32}$/;
const KEY = /^[A-Za-z0-9_\-./]{1,200}$/;

const ROLES = {
  job: { read: ["inbox/", "status/", "records/", "submissions/"], write: ["status/", "submissions/"], del: ["inbox/"] },
  admin: { read: ["inbox/", "status/", "records/", "submissions/", "published/"], write: ["submissions/", "published/"], del: ["inbox/", "status/", "submissions/", "published/"] },
};
const allowed = (list, key) => !key.includes("..") && KEY.test(key) && list.some((p) => key.startsWith(p));

async function jobApi(request, env, url) {
  const auth = (request.headers.get("authorization") || "").replace(/^Bearer /, "");
  const role = safeEq(auth, env.JOB_TOKEN) ? "job" : safeEq(auth, env.ADMIN_TOKEN) ? "admin" : null;
  if (!role) return json({ error: "no" }, 401);
  const R = ROLES[role], op = url.pathname.slice("/job/".length), key = url.searchParams.get("key") || "";
  if (op === "list") {
    const prefix = url.searchParams.get("prefix") || "";
    if (prefix.includes("..") || !(prefix === "" ? false : R.read.some((p) => prefix.startsWith(p)))) return json({ error: "prefix" }, 403);
    const keys = []; let cursor;
    do { const page = await env.BUCKET.list({ prefix, cursor, limit: 1000 }); keys.push(...page.objects.map((o) => ({ key: o.key, size: o.size, uploaded: o.uploaded }))); cursor = page.truncated ? page.cursor : undefined; } while (cursor && keys.length < 5000);
    return json({ keys });
  }
  if (op === "get" && request.method === "GET") {
    if (!allowed(R.read, key)) return json({ error: "key" }, 403);
    const o = await env.BUCKET.get(key);
    return o ? new Response(o.body, { headers: { "content-type": "application/octet-stream", "cache-control": "no-store" } }) : json({ error: "none" }, 404);
  }
  if (op === "put" && request.method === "PUT") {
    if (!allowed(R.write, key)) return json({ error: "key" }, 403);
    const len = Number(request.headers.get("content-length") || 0);
    if (len > 25 * 1024 * 1024) return json({ error: "size" }, 413);
    await env.BUCKET.put(key, request.body);
    return json({ ok: true });
  }
  if (op === "delete" && request.method === "POST") {
    if (!allowed(R.del, key)) return json({ error: "key" }, 403);
    await env.BUCKET.delete(key);
    return json({ ok: true });
  }
  return json({ error: "op" }, 404);
}

async function submit(request, env, url) {
  const sets = JSON.parse(env.SETS);
  const len = Number(request.headers.get("content-length") || 0);
  if (len > Object.keys(sets).length * L.MAX_UPLOAD_BYTES + L.MAX_BODY_EXTRA) return json({ error: `The upload is larger than ${L.MAX_UPLOAD_BYTES / 2 ** 20} MB per set.` }, 413);
  const ip = await ipHash(env, request.headers.get("cf-connecting-ip"));
  const a = await limiter(env, "attempt", ip);
  if (!a.ok) return json({ error: a.reason }, 429);
  let reserved = false;
  try {
    const fd = await request.formData();
    const fields = {};
    for (const k of ["name", "version", "type", "run", "params", "settings", "by", "contact", "consent"]) fields[k] = fd.get(k);
    const files = {};
    for (const [k, s] of Object.entries(sets)) { const f = await checkZip(fd.get(`file_${k}`), s.en); if (f) files[k] = f; }
    if (!Object.keys(files).length) throw new Refused("Upload at least one set's ZIP");
    const uploadedSets = Object.fromEntries(Object.keys(files).map((key) => [key, sets[key]]));
    fields.trained = Object.fromEntries(Object.keys(files).map((key) => [key, fd.get(`trained_${key}`)]));
    const form = checkForm(fields, uploadedSets);
    // the scoring job's queue must have room
    const waiting = new Set((await env.BUCKET.list({ prefix: "inbox/", limit: 1000 })).objects.map((o) => o.key.split("/")[1]));
    if (waiting.size >= L.QUEUE_MAX) return json({ error: "The scoring queue is full. Try again in a few minutes." }, 503);
    const r = await limiter(env, "reserve", ip);
    if (!r.ok) return json({ error: r.reason }, 429);
    reserved = true;
    const token = hex(crypto.getRandomValues(new Uint8Array(16)));
    const created = new Date().toISOString();
    for (const [k, f] of Object.entries(files)) await env.BUCKET.put(`inbox/${token}/${k}.zip`, f.stream(), { httpMetadata: { contentType: "application/zip" } });
    await env.BUCKET.put(`inbox/${token}/form.json`, JSON.stringify({ form, ip_hash: ip, created, sets: Object.keys(files) }));
    await env.BUCKET.put(`status/${token}.json`, JSON.stringify({ state: "received", created }));
    return json({ token });
  } catch (e) {
    if (reserved) await limiter(env, "release", ip);
    if (e instanceof Refused) return json({ error: e.message }, 400);
    console.error("submit failed", e && e.message);
    return json({ error: "Something went wrong on our side. Nothing was saved." }, 500);
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url), p = url.pathname;
    if (p.startsWith("/job/")) return jobApi(request, env, url);
    if (!gateOk(env, url, request)) return html("<!doctype html><meta charset=\"utf-8\"><meta name=\"robots\" content=\"noindex\"><title>Closed</title><p>The HeOCR open leaderboard upload form is closed for now. · טופס ההגשה סגור כרגע.", 503);
    const gate = env.GATE_KEY ? url.searchParams.get("k") || request.headers.get("x-gate-key") : "";
    if (request.method === "GET" && p === "/") return html(formPage(JSON.parse(env.SETS), gate));
    if (request.method === "POST" && p === "/api/submit") return submit(request, env, url);
    let m;
    if (request.method === "GET" && (m = p.match(/^\/r\/([0-9a-f]{32})$/))) return html(resultPage(m[1], gate));
    if (request.method === "GET" && (m = p.match(/^\/api\/status\/([0-9a-f]{32})$/))) {
      const o = await env.BUCKET.get(`status/${m[1]}.json`);
      return o ? new Response(o.body, { headers: JSON_HEADERS }) : json({ error: "unknown" }, 404);
    }
    return json({ error: "not found" }, 404);
  },
};
