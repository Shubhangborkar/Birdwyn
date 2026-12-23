// Birdwyn relay (Cloudflare Worker).
// Gives the phone app a permanent workers.dev address. The laptop runs a free
// Cloudflare quick tunnel whose address changes on every restart, and it
// registers each new address here (POST /__register, with a shared secret).
// Every other request is passed straight through to the laptop, which does
// its own login check, so this Worker never stores any bird data.
//
// Setup (see worker/README.md): create a KV namespace bound as BB, set the
// REGISTER_SECRET secret, deploy, and put the same secret in relay.json.

const OFFLINE = `<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
<title>Birdwyn</title><body style="margin:0;min-height:100vh;display:grid;place-items:center;
background:#070b16;color:#e2e8f0;font-family:system-ui,sans-serif;text-align:center;padding:24px">
<div><div style="font-size:56px">🪶</div><h2>Home is offline</h2>
<p style="color:#94a3b8">The laptop at home isn't reachable right now.<br>It will come back automatically when the laptop is on.</p>
<script>setTimeout(()=>location.reload(),20000)</script></div>`;

function timingSafeEqual(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname === "/__register") {
      if (request.method !== "POST" || !timingSafeEqual(request.headers.get("x-register-secret") || "", env.REGISTER_SECRET || "")) {
        return new Response("forbidden", { status: 403 });
      }
      const { origin } = await request.json().catch(() => ({}));
      if (typeof origin !== "string" || !/^https:\/\/[a-z0-9-]+\.trycloudflare\.com$/.test(origin)) {
        return new Response("bad origin", { status: 400 });
      }
      await env.BB.put("origin", origin);
      return Response.json({ ok: true });
    }

    const origin = await env.BB.get("origin", { cacheTtl: 30 });
    if (!origin) return new Response(OFFLINE, { status: 503, headers: { "content-type": "text/html; charset=utf-8" } });

    const target = new URL(url.pathname + url.search, origin);
    const headers = new Headers(request.headers);
    headers.delete("host");
    let resp;
    try {
      resp = await fetch(target, {
        method: request.method,
        headers,
        body: ["GET", "HEAD"].includes(request.method) ? undefined : request.body,
        redirect: "manual",
      });
    } catch (e) {
      resp = null;
    }
    // The tunnel answers 502/530 when the laptop or its tunnel is down.
    if (!resp || resp.status === 530 || resp.status === 502 || resp.status === 1033) {
      const accept = request.headers.get("accept") || "";
      if (request.method === "GET" && accept.includes("text/html")) {
        return new Response(OFFLINE, { status: 503, headers: { "content-type": "text/html; charset=utf-8" } });
      }
      return new Response("home offline", { status: 503 });
    }
    const out = new Response(resp.body, resp);
    // Redirects from the laptop point at its own path; keep them on this address.
    const loc = out.headers.get("location");
    if (loc && loc.startsWith(origin)) out.headers.set("location", loc.slice(origin.length) || "/");
    return out;
  },
};
