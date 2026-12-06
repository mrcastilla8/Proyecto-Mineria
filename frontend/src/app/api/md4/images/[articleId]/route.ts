import fs from "node:fs";
import path from "node:path";
import { NextResponse } from "next/server";

const ARTICLE_ID_RE = /^\d{10}$/;

function resolveImagesRoot(): string | null {
  const root = process.env.HM_ARTIFACT_ROOT;
  if (!root) return null;
  const candidate = path.resolve(root, "md4", "images");
  if (!fs.existsSync(candidate)) return null;
  return fs.realpathSync(candidate);
}

export async function GET(
  _request: Request,
  context: { params: Promise<{ articleId: string }> },
) {
  const { articleId } = await context.params;
  if (!ARTICLE_ID_RE.test(articleId)) {
    return NextResponse.json({ error: "Identificador inválido" }, { status: 400 });
  }

  const imagesRoot = resolveImagesRoot();
  if (!imagesRoot) {
    return NextResponse.json({ error: "Fotografía no disponible" }, { status: 404 });
  }

  const filePath = path.join(imagesRoot, `${articleId}.jpg`);
  if (!fs.existsSync(filePath)) {
    return NextResponse.json({ error: "Fotografía no encontrada" }, { status: 404 });
  }

  let realFile: string;
  try {
    realFile = fs.realpathSync(filePath);
  } catch {
    return NextResponse.json({ error: "Fotografía no encontrada" }, { status: 404 });
  }

  const rel = path.relative(imagesRoot, realFile);
  if (rel.startsWith("..") || path.isAbsolute(rel)) {
    return NextResponse.json({ error: "Acceso denegado" }, { status: 403 });
  }

  try {
    const buffer = fs.readFileSync(realFile);
    return new NextResponse(buffer, {
      status: 200,
      headers: {
        "Content-Type": "image/jpeg",
        "Cache-Control": "public, max-age=86400, immutable",
      },
    });
  } catch {
    return NextResponse.json({ error: "Error leyendo fotografía" }, { status: 404 });
  }
}
