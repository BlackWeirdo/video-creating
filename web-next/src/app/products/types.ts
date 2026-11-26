export interface Product {
  id: number;
  workspace_id: number;
  name: string;
  material: string;
  facts: Record<string, string>;
  hidden: boolean | number;
  images?: string[];
  image_urls?: string[];
}
