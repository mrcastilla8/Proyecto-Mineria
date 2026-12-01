import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const SYNTHETIC_META = {
  model: "synthetic-contract-only",
  artifact_version: "e2e-test",
  source: "synthetic-contract-only",
  sha256: "0".repeat(64),
  unit: "artículos",
  period_start: null,
  period_end: null,
  partition: "validacion",
  sample_size: 3,
  limitations: ["SYNTHETIC_CONTRACT_TEST_ONLY"],
  provisional: true,
};

test.describe("MD4 Similitud semántica", () => {
  test("muestra estado no disponible honesto cuando backend responde 503", async ({ page }) => {
    await page.goto("/similitud");
    await expect(page.getByRole("heading", { level: 1, name: "Similitud textual de productos" })).toBeVisible();
    await expect(page.getByText("Artefactos MD4 no disponibles")).toBeVisible();
  });

  for (const size of [{ width: 1366, height: 768 }, { width: 1440, height: 900 }]) {
    test(`flujo completo interactivo, teclado y accesibilidad ${size.width}x${size.height}`, async ({ page }) => {
      await page.setViewportSize(size);

      await page.route("**/api/v1/md4/articulos*", async route => {
        const url = new URL(route.request().url());
        const q = (url.searchParams.get("q") ?? "").toLowerCase();
        const allItems = [
          {
            article_id: "0000000001",
            name: "Camisa Lino Clásica",
            product_type_name: "Shirt",
            color: "White",
            description: "Camisa ligera de lino manga larga",
          },
          {
            article_id: "0000000003",
            name: "Blusa Lino Suave",
            product_type_name: "Shirt",
            color: "Beige",
            description: "Blusa fresca de lino cuello abierto",
          },
          {
            article_id: "0000000006",
            name: "Polo Básico Diario",
            product_type_name: "T-shirt",
            color: "Black",
            description: "Polo cuello redondo algodón",
          },
        ];
        const filtered = q
          ? allItems.filter(i => i.article_id.includes(q) || i.name.toLowerCase().includes(q))
          : allItems;
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            data: { items: filtered, total: filtered.length, offset: 0, limit: 12 },
            metadata: SYNTHETIC_META,
          }),
        });
      });

      await page.route("**/api/v1/md4/similares", async route => {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            data: {
              origin: "0000000001",
              neighbors: [
                {
                  article: {
                    article_id: "0000000003",
                    name: "Blusa Lino Suave",
                    product_type_name: "Shirt",
                    color: "Beige",
                    description: "Blusa fresca de lino cuello abierto",
                  },
                  cosine: 0.9,
                },
              ],
            },
            metadata: { ...SYNTHETIC_META, unit: "similitud coseno [-1, 1]" },
          }),
        });
      });

      await page.route("**/api/v1/md4/evaluacion", async route => {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            data: {
              metrics: [
                {
                  name: "SBERT · proporcion_mismo_tipo_5",
                  value: 0.66,
                  metadata: { ...SYNTHETIC_META, model: "SBERT", unit: "proporción" },
                },
                {
                  name: "LSA · proporcion_mismo_tipo_5",
                  value: 0.54,
                  metadata: { ...SYNTHETIC_META, model: "LSA", unit: "proporción" },
                },
                {
                  name: "TF-IDF · proporcion_mismo_tipo_5",
                  value: 0.5,
                  metadata: { ...SYNTHETIC_META, model: "TF-IDF", unit: "proporción" },
                },
              ],
              notes: ["Evaluación automática estructural sintética E2E"],
              series: [],
            },
            metadata: SYNTHETIC_META,
          }),
        });
      });

      await page.goto("/similitud");
      await expect(page.getByText("Mostrando 1–3 de 3 artículos")).toBeVisible();

      await page.getByRole("button", { name: "Consultar 5 similares" }).click();
      await expect(page.getByText("Vecino similar")).toBeVisible();
      await expect(page.getByText("Mismo tipo de producto: Shirt")).toBeVisible();

      // Navegación por teclado entre pestañas Demostración -> Evaluación
      const demoTab = page.getByRole("tab", { name: "Demostración" });
      await demoTab.focus();
      await page.keyboard.press("ArrowRight");
      await expect(page.getByRole("tab", { name: "Evaluación" })).toHaveAttribute("aria-selected", "true");
      await expect(page.getByText("Comparación automática top-5: SBERT, LSA y TF-IDF")).toBeVisible();

      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
      expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze()).violations).toEqual([]);
    });
  }
});
