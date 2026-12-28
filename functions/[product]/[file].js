// Cloudflare Pages Function for /<product-id>/<file>.
//
// For a package request such as /k-pilot/K_Pilot_v1.2.0.zip it looks the file
// up in catalog.json and streams the matching GitHub Release asset, so
// customers and desktop apps only ever talk to dl.keeniche.com (one domain to
// allow-list). Only zips that are listed in the catalog can be fetched.
//
// Anything that is not a .zip (for example /k-pilot/latest.json) is served as a
// normal static file from site/.

const REPO = "keeniche-IT/keeniche-downloads";
const TAG_RE = /^[A-Za-z0-9._-]+$/;

async function loadCatalog(env, request) {
  try {
    const r = await env.ASSETS.fetch(new URL("/catalog.json", request.url));
    return r.ok ? await r.json() : null;
  } catch (e) {
    return null;
  }
}

export async function onRequest(context) {
  const { request, params, env } = context;
  const productId = String(params.product || "");
  const file = String(params.file || "");

  if (!file.toLowerCase().endsWith(".zip")) return env.ASSETS.fetch(request);

  if (request.method !== "GET" && request.method !== "HEAD") {
    return new Response("Method Not Allowed", { status: 405, headers: { Allow: "GET, HEAD" } });
  }

  const catalog = await loadCatalog(env, request);
  const products = catalog && Array.isArray(catalog.products) ? catalog.products : [];
  const product = products.find((p) => p && p.id === productId);
  const entries = product ? [product.latest].concat(Array.isArray(product.history) ? product.history : []) : [];
  const entry = entries.find(
    (e) => e && e.filename === file && e.url && typeof e.tag === "string" && TAG_RE.test(e.tag)
  );
  if (!entry) return new Response("Not Found", { status: 404 });

  const src =
    "https://github.com/" + REPO + "/releases/download/" +
    encodeURIComponent(entry.tag) + "/" + encodeURIComponent(file);
  const up = new Headers({ "User-Agent": "keeniche-dl-proxy" });
  const range = request.headers.get("Range");
  if (range) up.set("Range", range);

  let upstream;
  try {
    upstream = await fetch(src, {
      method: request.method,
      headers: up,
      redirect: "follow",
      cf: { cacheEverything: true, cacheTtl: 86400 },
    });
  } catch (e) {
    return new Response("Upstream unavailable", { status: 502 });
  }
  if (upstream.status === 404) return new Response("Not Found", { status: 404 });
  if (upstream.status !== 200 && upstream.status !== 206) {
    return new Response("Upstream error", { status: 502 });
  }

  const h = new Headers();
  h.set("Content-Type", "application/zip");
  h.set("Content-Disposition", 'attachment; filename="' + file.replace(/"/g, "") + '"');
  h.set("Accept-Ranges", "bytes");
  h.set("Cache-Control", "public, max-age=3600");
  h.set("X-Content-Type-Options", "nosniff");
  h.set("X-Robots-Tag", "noindex, nofollow");
  for (const k of ["Content-Length", "Content-Range"]) {
    const v = upstream.headers.get(k);
    if (v) h.set(k, v);
  }
  return new Response(request.method === "HEAD" ? null : upstream.body, {
    status: upstream.status,
    headers: h,
  });
}
