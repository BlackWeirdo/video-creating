import { proxyFreeCutPage } from "@/lib/proxy";

export const dynamic = "force-dynamic";

type RouteContext = {
  params: Promise<{ path?: string[] }>;
};

export async function GET(request: Request, context: RouteContext): Promise<Response> {
  const { path } = await context.params;
  return proxyFreeCutPage(request, "projects", path);
}

export async function HEAD(request: Request, context: RouteContext): Promise<Response> {
  const { path } = await context.params;
  return proxyFreeCutPage(request, "projects", path);
}
