#!/usr/bin/env node
// End-to-end check of the runner scripts against the real Worker handler.
//
// This does not re-implement the Worker. It imports the deployed worker file,
// gives it a fake Supabase and a captured Telegram API, and calls the exported
// fetch handler with real Request objects. So the 400 for a missing body.token,
// the 401 for a bad or stale signature, the 404 for an unknown user and the
// text that reaches the reply path are all produced by the Worker's own code,
// not by a copy of it.
//
// Usage (node 18+, no dependencies):
//
//     node tests/worker_standin.mjs --worker /path/to/worker_v3.js --repo .
//
// Point --worker at the patched file (worker_v3.js with
// worker_v3-job-credentials.patch applied). The last checks also import the
// unpatched file, if you pass it with --base-worker, to show the route really
// is what the patch adds.

import http from "node:http";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawn } from "node:child_process";
import { webcrypto } from "node:crypto";
import { pathToFileURL } from "node:url";

const subtle = webcrypto.subtle;

// --------------------------------------------------------------------------
// arguments
// --------------------------------------------------------------------------
function arg(name, fallback = "") {
  const index = process.argv.indexOf(`--${name}`);
  return index > -1 && process.argv[index + 1] ? process.argv[index + 1] : fallback;
}

const WORKER_PATH = path.resolve(arg("worker"));
const BASE_WORKER_PATH = arg("base-worker") ? path.resolve(arg("base-worker")) : "";
const REPO = path.resolve(arg("repo", process.cwd()));

if (!WORKER_PATH || !fs.existsSync(WORKER_PATH)) {
  console.error("usage: node tests/worker_standin.mjs --worker /path/to/worker_v3.js [--base-worker /path/to/worker_v3.orig.js] [--repo .]");
  process.exit(2);
}

const SECRET = "standin-secret-do-not-use";
const CREDS_KEY = Buffer.from("0123456789abcdef0123456789abcdef").toString("base64");
const USER_ID = "user-standin-1";
const TELEGRAM_ID = "7269019815";
const BOT_TOKEN = "123456:standin-token";
const WORKSHOP_SECRET = "workshop-standin-secret";
const SCREENSHOT_HOSTS = "img.kairo.example";

const results = [];
function check(name, condition, detail = "") {
  results.push({ name, ok: Boolean(condition) });
  console.log(`${condition ? "ok  " : "FAIL"}  ${name}${condition || !detail ? "" : `: ${detail}`}`);
}

// --------------------------------------------------------------------------
// fake Supabase
// --------------------------------------------------------------------------
const users = [
  { id: USER_ID, telegram_id: TELEGRAM_ID, whatsapp_id: null, instagram_id: null, kairo_handle: "salah", platform: "telegram" },
];
const credentials = new Map();

function jsonResponse(status, payload) {
  return new Response(JSON.stringify(payload), { status, headers: { "content-type": "application/json" } });
}

const supabase = http.createServer((req, res) => {
  const url = new URL(req.url, "http://127.0.0.1");
  const chunks = [];
  req.on("data", (c) => chunks.push(c));
  req.on("end", () => {
    const body = Buffer.concat(chunks).toString("utf8");
    const send = (status, payload) => {
      res.writeHead(status, { "content-type": "application/json" });
      res.end(payload === undefined ? "" : JSON.stringify(payload));
    };

    if (url.pathname === "/rest/v1/users") {
      const filter = url.searchParams.get("id") || "";
      const id = filter.startsWith("eq.") ? decodeURIComponent(filter.slice(3)) : "";
      const rows = users.filter((u) => u.id === id);
      return send(200, rows);
    }

    if (url.pathname === "/rest/v1/job_credentials") {
      const filter = url.searchParams.get("job_id") || "";
      const jobId = filter.startsWith("eq.") ? decodeURIComponent(filter.slice(3)) : "";

      if (req.method === "DELETE") {
        // PostgREST with Prefer: return=representation returns the deleted rows,
        // and a second delete of the same key returns [] — the atomic claim.
        const row = credentials.get(jobId);
        if (!row) return send(200, []);
        credentials.delete(jobId);
        return send(200, [row]);
      }
      if (req.method === "POST") {
        const row = JSON.parse(body || "{}");
        credentials.set(row.job_id, row);
        return send(201, [row]);
      }
      const row = credentials.get(jobId);
      return send(200, row ? [row] : []);
    }

    return send(404, { message: "no such table" });
  });
});

// --------------------------------------------------------------------------
// outbound capture: Telegram / WhatsApp never leave this process
// --------------------------------------------------------------------------
let supabaseOrigin = "";
const sent = [];
const realFetch = globalThis.fetch;

globalThis.fetch = async (input, init) => {
  const url = typeof input === "string" ? input : input?.url || String(input);
  if (supabaseOrigin && url.startsWith(supabaseOrigin)) return realFetch(input, init);
  if (url.startsWith("https://api.telegram.org/")) {
    let payload = {};
    try {
      payload = JSON.parse(init?.body || "{}");
    } catch {
      payload = {};
    }
    sent.push({ kind: url.split("/").pop(), payload });
    return jsonResponse(200, { ok: true, result: { message_id: sent.length } });
  }
  if (url.startsWith("https://graph.facebook.com/")) {
    sent.push({ kind: "whatsapp", payload: { body: init?.body || "" } });
    return jsonResponse(200, { ok: true });
  }
  throw new Error(`stand-in: unexpected outbound fetch ${url}`);
};

// --------------------------------------------------------------------------
// worker servers
// --------------------------------------------------------------------------
async function loadWorker(file) {
  // The deployed file is ESM; give it an .mjs name so node does not guess.
  const target = path.join(fs.mkdtempSync(path.join(os.tmpdir(), "standin-")), "worker.mjs");
  fs.copyFileSync(file, target);
  const mod = await import(pathToFileURL(target).href);
  return mod.default;
}

function workerEnv(extra = {}) {
  return {
    SUPABASE_URL: supabaseOrigin,
    SUPABASE_KEY: "standin-service-key",
    BROWSER_AGENT_SECRET: SECRET,
    CREDS_KEY,
    SCREENSHOT_URL_HOSTS: SCREENSHOT_HOSTS,
    TELEGRAM_BOT_TOKEN: BOT_TOKEN,
    ...extra,
  };
}

function startWorker(worker, env) {
  const server = http.createServer((req, res) => {
    const chunks = [];
    req.on("data", (c) => chunks.push(c));
    req.on("end", async () => {
      const body = Buffer.concat(chunks);
      const headers = new Headers();
      for (const [k, v] of Object.entries(req.headers)) {
        if (typeof v === "string") headers.set(k, v);
      }
      const request = new Request(`http://127.0.0.1${req.url}`, {
        method: req.method,
        headers,
        body: ["GET", "HEAD"].includes(req.method) ? undefined : body,
      });
      try {
        const response = await worker.fetch(request, env, { waitUntil() {} });
        const text = await response.text();
        res.writeHead(response.status, { "content-type": response.headers.get("content-type") || "text/plain" });
        res.end(text);
      } catch (err) {
        res.writeHead(500, { "content-type": "text/plain" });
        res.end(`stand-in worker error: ${err?.message || err}`);
      }
    });
  });
  return new Promise((resolve) => {
    server.listen(0, "127.0.0.1", () => resolve({ server, port: server.address().port }));
  });
}

// --------------------------------------------------------------------------
// helpers
// --------------------------------------------------------------------------
async function hmacHex(secret, message) {
  const key = await subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const mac = await subtle.sign("HMAC", key, new TextEncoder().encode(message));
  return [...new Uint8Array(mac)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function encryptCreds(password) {
  const raw = Uint8Array.from(Buffer.from(CREDS_KEY, "base64"));
  const iv = webcrypto.getRandomValues(new Uint8Array(12));
  const key = await subtle.importKey("raw", raw, { name: "AES-GCM" }, false, ["encrypt"]);
  const ct = await subtle.encrypt({ name: "AES-GCM", iv }, key, new TextEncoder().encode(password));
  return {
    password_enc: Buffer.from(ct).toString("base64"),
    iv: Buffer.from(iv).toString("base64"),
  };
}

function seedCredentials(jobId, { username = "salah@example.com", password = "hunter2-not-real", fields = {}, expiresInMs = 30 * 60 * 1000 } = {}) {
  return encryptCreds(password).then((enc) => {
    credentials.set(jobId, {
      job_id: jobId,
      user_id: USER_ID,
      username,
      password_enc: enc.password_enc,
      iv: enc.iv,
      fields,
      created_at: new Date().toISOString(),
      expires_at: new Date(Date.now() + expiresInMs).toISOString(),
    });
  });
}

async function postJson(port, pathname, body, headers = {}) {
  const response = await realFetch(`http://127.0.0.1:${port}${pathname}`, {
    method: "POST",
    headers: { "content-type": "application/json", ...headers },
    body: JSON.stringify(body),
  });
  const text = await response.text();
  let parsed = null;
  try {
    parsed = JSON.parse(text);
  } catch {
    parsed = null;
  }
  return { status: response.status, text, json: parsed };
}

async function getJson(port, pathname, headers = {}) {
  const response = await realFetch(`http://127.0.0.1:${port}${pathname}`, { method: "GET", headers });
  const text = await response.text();
  let parsed = null;
  try {
    parsed = JSON.parse(text);
  } catch {
    parsed = null;
  }
  return { status: response.status, text, json: parsed };
}

function runPython(script, args, env) {
  // Async on purpose: the Worker stand-in lives in this process, so a blocking
  // spawn would deadlock the very server the script is calling.
  return new Promise((resolve) => {
    const child = spawn("python3", [path.join(REPO, script), ...args], {
      cwd: REPO,
      env: { ...process.env, ...env },
    });
    let out = "";
    child.stdout.on("data", (c) => (out += c.toString()));
    child.stderr.on("data", (c) => (out += c.toString()));
    const timer = setTimeout(() => child.kill("SIGKILL"), 30000);
    child.on("close", (code) => {
      clearTimeout(timer);
      resolve({ code, out });
    });
  });
}

function tempDir() {
  return fs.mkdtempSync(path.join(os.tmpdir(), "standin-job-"));
}

// --------------------------------------------------------------------------
// the run
// --------------------------------------------------------------------------
async function main() {
  await new Promise((resolve) => supabase.listen(0, "127.0.0.1", resolve));
  supabaseOrigin = `http://127.0.0.1:${supabase.address().port}`;

  const worker = await loadWorker(WORKER_PATH);
  const { server: workerServer, port } = await startWorker(worker, workerEnv());

  // ---- 1. the real notify.py, end to end -----------------------------------
  const dir = tempDir();
  const jobPath = path.join(dir, "job.json");
  const resultPath = path.join(dir, "result.json");
  fs.writeFileSync(
    jobPath,
    JSON.stringify({
      job_id: "job_standin_001",
      user_id: USER_ID,
      platform: "telegram",
      task_type: "video_or_code",
      description: "اعمل فيديو قصير",
      callback_url: "https://worker.example/api/workshop/callback",
    }),
  );
  fs.writeFileSync(resultPath, JSON.stringify({ status: "ok", duration_ms: 4210, outputs: { video: "clip.mp4" } }));

  sent.length = 0;
  const happy = await runPython(
    "scripts/notify.py",
    ["--job", jobPath, "--result", resultPath, "--outcome", "success", "--base-url", `http://127.0.0.1:${port}`],
    { BROWSER_AGENT_SECRET: SECRET, SCREENSHOT_HOSTS: "" },
  );
  check("notify.py posts and the Worker accepts it", happy.code === 0 && /delivered \(200\)/.test(happy.out), happy.out.trim());
  const reply = sent.find((m) => m.kind === "sendMessage");
  check("the Worker sent one Telegram message", Boolean(reply));
  check("it went to the user's telegram_id", reply?.payload?.chat_id === TELEGRAM_ID, JSON.stringify(reply?.payload?.chat_id));
  check("body.text reached the reply path", Boolean(reply?.payload?.text?.includes("video_or_code")), reply?.payload?.text || "");
  check("the Worker's own prefix is on it", Boolean(reply?.payload?.text?.includes("تحديث المتصفح السحابي")), reply?.payload?.text || "");

  // ---- 2. the Worker's own 400 for a missing body.token --------------------
  sent.length = 0;
  const noToken = await postJson(port, "/api/browser/callback", { job_id: "job_x", user_id: USER_ID, ts: Math.floor(Date.now() / 1000), text: "hi" });
  check("missing body.token is the Worker's 400", noToken.status === 400 && noToken.json?.error === "Missing required callback fields", `${noToken.status} ${noToken.text}`);
  check("a 400 sends nothing to the user", sent.length === 0);

  // ---- 3. bad and stale signatures ----------------------------------------
  const now = Math.floor(Date.now() / 1000);
  const badSig = await postJson(port, "/api/browser/callback", {
    job_id: "job_x",
    user_id: USER_ID,
    ts: now,
    token: "0".repeat(64),
    text: "hi",
  });
  check("a wrong token is 401 Bad signature", badSig.status === 401 && badSig.json?.error === "Bad signature", `${badSig.status} ${badSig.text}`);

  const staleTs = now - 400;
  const staleSig = await hmacHex(SECRET, `callback:job_x.${USER_ID}.${staleTs}`);
  const stale = await postJson(port, "/api/browser/callback", {
    job_id: "job_x",
    user_id: USER_ID,
    ts: staleTs,
    token: staleSig,
    text: "hi",
  });
  check("a valid signature outside 300s is 401", stale.status === 401 && stale.json?.error === "Bad signature", `${stale.status} ${stale.text}`);

  // ---- 4. result without text sends nothing (finding #2, reproduced) -------
  sent.length = 0;
  const ts2 = Math.floor(Date.now() / 1000);
  const noText = await postJson(port, "/api/browser/callback", {
    job_id: "job_x",
    user_id: USER_ID,
    ts: ts2,
    token: await hmacHex(SECRET, `callback:job_x.${USER_ID}.${ts2}`),
    status: "ok",
    result: { outputs: { video: "clip.mp4" } },
    error: null,
  });
  check("a body with result but no text is accepted and sends nothing", noText.status === 200 && sent.length === 0, `${noText.status} ${sent.length} sends`);

  // ---- 5. unknown user -----------------------------------------------------
  const ts3 = Math.floor(Date.now() / 1000);
  const unknown = await postJson(port, "/api/browser/callback", {
    job_id: "job_x",
    user_id: "user-nobody",
    ts: ts3,
    token: await hmacHex(SECRET, `callback:job_x.user-nobody.${ts3}`),
    text: "hi",
  });
  check("an unknown user is 404", unknown.status === 404, `${unknown.status} ${unknown.text}`);

  // ---- 6. screenshot_url handling -----------------------------------------
  sent.length = 0;
  const ts4 = Math.floor(Date.now() / 1000);
  const shot = await postJson(port, "/api/browser/callback", {
    job_id: "job_x",
    user_id: USER_ID,
    ts: ts4,
    token: await hmacHex(SECRET, `callback:job_x.${USER_ID}.${ts4}`),
    text: "اللقطة جاهزة",
    screenshot_url: "https://img.kairo.example/shot.png",
  });
  const photo = sent.find((m) => m.kind === "sendPhoto");
  check("an allowlisted screenshot_url becomes a photo", shot.status === 200 && Boolean(photo), `${shot.status} ${sent.map((m) => m.kind).join(",")}`);
  check("body.text becomes the photo caption", Boolean(photo?.payload?.caption?.includes("اللقطة جاهزة")), photo?.payload?.caption || "");

  sent.length = 0;
  const ts5 = Math.floor(Date.now() / 1000);
  const badShot = await postJson(port, "/api/browser/callback", {
    job_id: "job_x",
    user_id: USER_ID,
    ts: ts5,
    token: await hmacHex(SECRET, `callback:job_x.${USER_ID}.${ts5}`),
    text: "بدون لقطة",
    screenshot_url: "https://evil.example/shot.png",
  });
  check("an unlisted screenshot host falls back to text", badShot.status === 200 && sent.some((m) => m.kind === "sendMessage") && !sent.some((m) => m.kind === "sendPhoto"), sent.map((m) => m.kind).join(","));

  // ---- 7. credentials: the real fetch_credentials.py ----------------------
  await seedCredentials("job_standin_001", { fields: { otp_seed: "abc123" } });
  const credsPath = path.join(dir, "creds.json");
  const claim = await runPython(
    "scripts/fetch_credentials.py",
    ["--job", jobPath, "--out", credsPath],
    { WORKER_BASE_URL: `http://127.0.0.1:${port}`, BROWSER_AGENT_SECRET: SECRET },
  );
  const claimed = JSON.parse(fs.readFileSync(credsPath, "utf8"));
  check("fetch_credentials.py claims the row", claim.code === 0 && claimed.present === true, claim.out.trim());
  check("it gets the username back", claimed.username === "salah@example.com", JSON.stringify(claimed.username));
  check("it gets the decrypted password back", claimed.password === "hunter2-not-real", JSON.stringify(claimed.password));
  check("it gets the extra fields back", claimed.fields?.otp_seed === "abc123", JSON.stringify(claimed.fields));
  check("the row is deleted after the claim", !credentials.has("job_standin_001"));

  const credsPath2 = path.join(dir, "creds2.json");
  const replay = await runPython(
    "scripts/fetch_credentials.py",
    ["--job", jobPath, "--out", credsPath2],
    { WORKER_BASE_URL: `http://127.0.0.1:${port}`, BROWSER_AGENT_SECRET: SECRET },
  );
  const replayed = JSON.parse(fs.readFileSync(credsPath2, "utf8"));
  check("a second claim is a 404 (single use)", replay.code === 0 && replayed.present === false, replay.out.trim());

  // ---- 8. credentials: stale, bad signature, expired ----------------------
  const credTs = Math.floor(Date.now() / 1000) - 400;
  const staleCreds = await getJson(
    port,
    `/api/job-credentials?job_id=job_standin_001&ts=${credTs}`,
    { "x-kairo-signature": await hmacHex(SECRET, `credentials:job_standin_001.${credTs}`) },
  );
  check("a stale credentials timestamp is 401", staleCreds.status === 401 && staleCreds.json?.error === "Stale timestamp", `${staleCreds.status} ${staleCreds.text}`);

  const freshTs = Math.floor(Date.now() / 1000);
  const badCreds = await getJson(
    port,
    `/api/job-credentials?job_id=job_standin_001&ts=${freshTs}`,
    { "x-kairo-signature": "0".repeat(64) },
  );
  check("a bad credentials signature is 401", badCreds.status === 401 && badCreds.json?.error === "Bad signature", `${badCreds.status} ${badCreds.text}`);

  await seedCredentials("job_expired_001", { expiresInMs: -60000 });
  const expTs = Math.floor(Date.now() / 1000);
  const expired = await getJson(
    port,
    `/api/job-credentials?job_id=job_expired_001&ts=${expTs}`,
    { "x-kairo-signature": await hmacHex(SECRET, `credentials:job_expired_001.${expTs}`) },
  );
  check("an expired row is 404", expired.status === 404, `${expired.status} ${expired.text}`);
  check("an expired row is still deleted", !credentials.has("job_expired_001"));

  // ---- 9. the two callback routes, side by side ---------------------------
  const { server: wsServer, port: wsPort } = await startWorker(worker, workerEnv({ WORKSHOP_SECRET }));
  const noSecret = await postJson(wsPort, "/api/workshop/callback", { user_id: USER_ID, text: "hi" });
  check("/api/workshop/callback without body.secret is 403", noSecret.status === 403, `${noSecret.status} ${noSecret.text}`);
  sent.length = 0;
  const withSecret = await postJson(wsPort, "/api/workshop/callback", { secret: WORKSHOP_SECRET, user_id: USER_ID, text: "من مسار الورشة" });
  check("/api/workshop/callback accepts body.secret and sends body.text", withSecret.status === 200 && sent.some((m) => m.kind === "sendMessage"), `${withSecret.status}`);
  wsServer.close();

  if (BASE_WORKER_PATH && fs.existsSync(BASE_WORKER_PATH)) {
    const baseWorker = await loadWorker(BASE_WORKER_PATH);
    const { server: baseServer, port: basePort } = await startWorker(baseWorker, workerEnv({ WORKSHOP_SECRET }));

    const baseCredTs = Math.floor(Date.now() / 1000);
    const baseCreds = await getJson(
      basePort,
      `/api/job-credentials?job_id=job_standin_001&ts=${baseCredTs}`,
      { "x-kairo-signature": await hmacHex(SECRET, `credentials:job_standin_001.${baseCredTs}`) },
    );
    check("the unpatched Worker has no /api/job-credentials route", baseCreds.status !== 200, `${baseCreds.status}`);

    const baseToken = await postJson(basePort, "/api/workshop/callback", {
      user_id: USER_ID,
      ts: Math.floor(Date.now() / 1000),
      token: "a".repeat(64),
      text: "hi",
    });
    check("the workshop route rejects a token-only body (403, not 400)", baseToken.status === 403, `${baseToken.status} ${baseToken.text}`);
    baseServer.close();
  } else {
    console.log("note  --base-worker not given, skipped the unpatched-Worker checks");
  }

  workerServer.close();
  supabase.close();

  const failed = results.filter((r) => !r.ok);
  console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
  process.exit(failed.length ? 1 : 0);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
