import fs from "node:fs";
import path from "node:path";
import { NextResponse } from "next/server";

export type PreparedCaseItem = {
  article_id: string;
  name: string;
  product_type_name: string;
  origin_has_photo: boolean;
  neighbors_with_photo: number;
};

export async function GET() {
  const root = process.env.HM_ARTIFACT_ROOT;
  if (!root) {
    return NextResponse.json({ cases: [] });
  }
  const manifestPath = path.resolve(root, "md4", "prepared_cases_manifest.json");
  if (!fs.existsSync(manifestPath)) {
    return NextResponse.json({ cases: [] });
  }
  try {
    const raw = fs.readFileSync(manifestPath, "utf-8");
    const parsed = JSON.parse(raw) as { prepared_cases?: PreparedCaseItem[] };
    const cases = Array.isArray(parsed.prepared_cases) ? parsed.prepared_cases : [];
    return NextResponse.json({ cases });
  } catch {
    return NextResponse.json({ cases: [] });
  }
}
