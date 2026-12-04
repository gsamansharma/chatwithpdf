interface Env {
  BACKEND_URL: string;
  ASSETS: { fetch: (request: Request) => Promise<Response> };
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);

    if (url.pathname.startsWith("/api/")) {
      const backendBase = (env.BACKEND_URL || "").replace(/\/+$/, "");
      if (!backendBase) {
        return new Response(
          JSON.stringify({ detail: "BACKEND_URL is not configured." }),
          { status: 500, headers: { "content-type": "application/json" } },
        );
      }

      const targetUrl = `${backendBase}${url.pathname}${url.search}`;
      const headers = new Headers(request.headers);
      headers.delete("host");

      const init: RequestInit = {
        method: request.method,
        headers,
        redirect: "manual",
      };
      if (request.method !== "GET" && request.method !== "HEAD") {
        init.body = request.body;
      }

      const upstream = await fetch(targetUrl, init);
      return new Response(upstream.body, {
        status: upstream.status,
        statusText: upstream.statusText,
        headers: upstream.headers,
      });
    }

    return env.ASSETS.fetch(request);
  },
};
