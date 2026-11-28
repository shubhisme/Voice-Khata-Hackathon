import type { NextRequest } from "next/server";

// Runtime proxy: browser -> web origin /api/* -> api service /api/*.
//
// Why a Route Handler and not next.config rewrites: with `output: "standalone"`, rewrites
// are serialized at build time, so the api address would be frozen into the image. This
// handler reads API_INTERNAL_URL on every request, so compose (or a .env) can change it
// without rebuilding. Default matches the compose service name.
const DEFAULT_API_INTERNAL_URL = "http://api:8000";
const UPSTREAM_TIMEOUT_MS = 15_000;
// The mic route waits for speech-to-text, which has its own 15 s timeout plus one retry.
const AUDIO_UPSTREAM_TIMEOUT_MS = 45_000;

// Hop-by-hop and length/encoding headers must not be forwarded verbatim.
const STRIPPED_REQUEST_HEADERS = new Set([
  "connection",
  "content-length",
  "host",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailer",
  "transfer-encoding",
  "upgrade",
]);
// fetch() already decompressed the body, so the original encoding/length are wrong now.
const STRIPPED_RESPONSE_HEADERS = new Set([
  ...STRIPPED_REQUEST_HEADERS,
  "content-encoding",
  "set-cookie", // re-added below one by one, so multiple cookies survive
]);

function apiBaseUrl(): string {
  return (process.env.API_INTERNAL_URL || DEFAULT_API_INTERNAL_URL).replace(/\/+$/, "");
}

async function proxy(
  request: NextRequest,
  context: RouteContext<"/api/[...path]">,
): Promise<Response> {
  const { path } = await context.params;
  const target = new URL(`${apiBaseUrl()}/api/${path.map(encodeURIComponent).join("/")}`);
  target.search = request.nextUrl.search;

  const headers = new Headers();
  request.headers.forEach((value, key) => {
    if (!STRIPPED_REQUEST_HEADERS.has(key.toLowerCase())) headers.set(key, value);
  });
  headers.set("x-forwarded-host", request.headers.get("host") ?? "");
  headers.set("x-forwarded-proto", request.nextUrl.protocol.replace(":", ""));

  const hasBody = request.method !== "GET" && request.method !== "HEAD";
  const init: RequestInit & { duplex?: "half" } = {
    method: request.method,
    headers,
    redirect: "manual",
    cache: "no-store",
    signal: AbortSignal.timeout(
      path.join("/") === "turn/audio" ? AUDIO_UPSTREAM_TIMEOUT_MS : UPSTREAM_TIMEOUT_MS,
    ),
  };
  if (hasBody) {
    init.body = request.body;
    init.duplex = "half"; // required by Node fetch for streamed request bodies
  }

  let upstream: Response;
  try {
    upstream = await fetch(target, init);
  } catch {
    return Response.json(
      { error: "api_unreachable", detail: "The web server could not reach the api service." },
      { status: 502 },
    );
  }

  const responseHeaders = new Headers();
  upstream.headers.forEach((value, key) => {
    if (!STRIPPED_RESPONSE_HEADERS.has(key.toLowerCase())) responseHeaders.set(key, value);
  });
  for (const cookie of upstream.headers.getSetCookie()) {
    responseHeaders.append("set-cookie", cookie);
  }

  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: responseHeaders,
  });
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
export const OPTIONS = proxy;
