import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { GET } from "../src/app/api/md4/images/[articleId]/route";

describe("MD4 image route security and serving", () => {
  const originalRoot = process.env.HM_ARTIFACT_ROOT;
  let tmpRoot: string | null = null;

  afterEach(() => {
    process.env.HM_ARTIFACT_ROOT = originalRoot;
    if (tmpRoot && fs.existsSync(tmpRoot)) {
      fs.rmSync(tmpRoot, { recursive: true, force: true });
      tmpRoot = null;
    }
  });

  it("rejects non-10-digit or traversal article IDs with 400", async () => {
    for (const badId of ["123", "abcdefghij", "../secret", "0503569028.jpg"]) {
      const res = await GET(new Request("http://localhost/api/md4/images/x"), {
        params: Promise.resolve({ articleId: badId }),
      });
      expect(res.status).toBe(400);
    }
  });

  it("returns 404 when image file is missing", async () => {
    tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), "md4-img-test-"));
    fs.mkdirSync(path.join(tmpRoot, "md4", "images"), { recursive: true });
    process.env.HM_ARTIFACT_ROOT = tmpRoot;

    const res = await GET(new Request("http://localhost/api/md4/images/0999999999"), {
      params: Promise.resolve({ articleId: "0999999999" }),
    });
    expect(res.status).toBe(404);
  });

  it("serves valid JPEG with image/jpeg and cache headers", async () => {
    tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), "md4-img-test-"));
    const imgDir = path.join(tmpRoot, "md4", "images");
    fs.mkdirSync(imgDir, { recursive: true });
    fs.writeFileSync(path.join(imgDir, "0503569028.jpg"), Buffer.from([0xff, 0xd8, 0xff, 0xd9]));
    process.env.HM_ARTIFACT_ROOT = tmpRoot;

    const res = await GET(new Request("http://localhost/api/md4/images/0503569028"), {
      params: Promise.resolve({ articleId: "0503569028" }),
    });
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toBe("image/jpeg");
    expect(res.headers.get("Cache-Control")).toContain("max-age=86400");
  });
});
