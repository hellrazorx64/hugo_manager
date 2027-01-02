/**
 * Cloudflare Worker for Hugo Scheduling + Contact Form -> R2 Bucket -> ERPNext
 *
 * Bindings required in wrangler.toml / Cloudflare Dashboard:
 *   - R2 Bucket binding: LEADS_BUCKET
 *   - Secret env var (optional): TURNSTILE_SECRET_KEY
 */

const CORS_HEADERS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
};

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json",
      "Cache-Control": "no-store",
      ...CORS_HEADERS,
    },
  });
}

async function verifyTurnstile(token, secret, ip) {
  if (!secret) return true;
  if (!token) return false;
  const form = new FormData();
  form.append("secret", secret);
  form.append("response", token);
  if (ip) form.append("remoteip", ip);
  const res = await fetch("https://challenges.cloudflare.com/turnstile/v0/siteverify", {
    method: "POST",
    body: form,
  });
  const outcome = await res.json();
  return Boolean(outcome.success);
}

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") {
      return new Response(null, { headers: CORS_HEADERS });
    }

    const url = new URL(request.url);

    // 1. Serve live availability.json directly from R2
    if (request.method === "GET" && url.pathname === "/availability.json") {
      const obj = await env.LEADS_BUCKET.get("availability.json");
      if (!obj) {
        return jsonResponse({ days: [], error: "availability.json not found" }, 404);
      }
      return new Response(obj.body, {
        headers: {
          "Content-Type": "application/json",
          "Cache-Control": "no-store",
          ...CORS_HEADERS,
        },
      });
    }

    // 2. Contact / custom form submissions:
    //    POST /api/contact -> leads/pending/<ts>_<uuid>.json
    //    POST /api/form/<form_key> -> forms/<form_key>/pending/<ts>_<uuid>.json
    if (
      request.method === "POST" &&
      (url.pathname === "/api/contact" || url.pathname.startsWith("/api/form/"))
    ) {
      const body = await request.json();
      const ok = await verifyTurnstile(
        body.turnstile_token,
        env.TURNSTILE_SECRET_KEY,
        request.headers.get("CF-Connecting-IP")
      );
      if (!ok) return jsonResponse({ error: "Turnstile verification failed" }, 403);

      const formKey = url.pathname.startsWith("/api/form/")
        ? url.pathname.slice("/api/form/".length).replace(/[^a-zA-Z0-9_-]/g, "")
        : (body.form_key || "").replace(/[^a-zA-Z0-9_-]/g, "");

      const id = crypto.randomUUID();
      const ts = new Date().toISOString().replace(/[:.]/g, "-");
      const key = formKey
        ? `forms/${formKey}/pending/${ts}_${id}.json`
        : `leads/pending/${ts}_${id}.json`;

      await env.LEADS_BUCKET.put(
        key,
        JSON.stringify({
          type: "form",
          form_key: formKey || "contact",
          received_at: new Date().toISOString(),
          name: body.name || "",
          email: body.email || "",
          phone: body.phone || "",
          message: body.message || body.notes || "",
          fields: body.fields || {},
          site: body.site || "",
        }),
        { httpMetadata: { contentType: "application/json" } }
      );

      return jsonResponse({ ok: true, id, key, form_key: formKey || "contact" });
    }

    // 3. Booking requests -> bookings/pending/<ts>_<uuid>.json + immediately hold slot
    if (request.method === "POST" && url.pathname === "/api/book") {
      const body = await request.json();
      const ok = await verifyTurnstile(
        body.turnstile_token,
        env.TURNSTILE_SECRET_KEY,
        request.headers.get("CF-Connecting-IP")
      );
      if (!ok) return jsonResponse({ error: "Turnstile verification failed" }, 403);

      if (!body.iso_start || !body.name || !body.email) {
        return jsonResponse({ error: "Missing required fields (name, email, iso_start)" }, 400);
      }

      // Immediately remove the booked slot from availability.json to prevent double-booking
      const availObj = await env.LEADS_BUCKET.get("availability.json");
      if (availObj) {
        const avail = await availObj.json();
        let found = false;
        for (const day of avail.days || []) {
          const before = day.slots.length;
          day.slots = day.slots.filter((s) => s.iso_start !== body.iso_start);
          if (day.slots.length < before) found = true;
        }
        avail.days = (avail.days || []).filter((d) => d.slots.length > 0);
        if (!found) {
          return jsonResponse({ error: "Selected slot is no longer available" }, 409);
        }
        await env.LEADS_BUCKET.put("availability.json", JSON.stringify(avail, null, 2), {
          httpMetadata: { contentType: "application/json" },
        });
      }

      const id = crypto.randomUUID();
      const ts = new Date().toISOString().replace(/[:.]/g, "-");
      const key = `bookings/pending/${ts}_${id}.json`;

      await env.LEADS_BUCKET.put(
        key,
        JSON.stringify({
          type: "booking",
          received_at: new Date().toISOString(),
          name: body.name,
          email: body.email,
          phone: body.phone || "",
          notes: body.notes || "",
          date: body.date || "",
          start: body.start || "",
          end: body.end || "",
          iso_start: body.iso_start,
          iso_end: body.iso_end || "",
          site: body.site || "",
        }),
        { httpMetadata: { contentType: "application/json" } }
      );

      return jsonResponse({ ok: true, id, key });
    }

    return jsonResponse({ error: "Not found" }, 404);
  },
};
