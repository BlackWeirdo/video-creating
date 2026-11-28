import { encodeBackendSegments, proxyToBackend } from "@/lib/proxy";

export const dynamic = "force-dynamic";

type RouteContext = {
  params: Promise<{ path: string[] }>;
};

async function handleMossTts(request: Request, context: RouteContext): Promise<Response> {
  const { path } = await context.params;
  const sub = encodeBackendSegments(path);
  return proxyToBackend(request, sub ? `/moss-tts/${sub}` : "/moss-tts");
}

export async function GET(request: Request, context: RouteContext): Promise<Response> {
  return handleMossTts(request, context);
}

export async function HEAD(request: Request, context: RouteContext): Promise<Response> {
  return handleMossTts(request, context);
}
