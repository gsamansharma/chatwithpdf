interface Env {
  BACKEND_URL: string;
}

export const onRequest: PagesFunction<Env> = async (context) => {
  const backendBase = (context.env.BACKEND_URL || "").replace(/\/+$/, "");
  if (!backendBase) {
    return new Response(
      JSON.stringify({ detail: "BACKEND_URL environment variable is not configured." }),
      { status: 500, headers: { "content-type": "application/json" } },
    );
  }

  const incomingUrl = new URL(context.request.url);
  const targetUrl = `${backendBase}${incomingUrl.pathname}${incomingUrl.search}`;

  const headers = new Headers(context.request.headers);
  headers.delete("host");

  const init: RequestInit = {
    method: context.request.method,
    headers,
    redirect: "manual",
  };

  if (context.request.method !== "GET" && context.request.method !== "HEAD") {
    init.body = context.request.body;
  }

  const upstream = await fetch(targetUrl, init);
  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: upstream.headers,
  });
};
