import { proxyFreeCutPage } from "@/lib/proxy";

export const dynamic = "force-dynamic";

export async function GET(request: Request): Promise<Response> {
  return proxyFreeCutPage(request, "changelog");
}

export async function HEAD(request: Request): Promise<Response> {
  return proxyFreeCutPage(request, "changelog");
}
