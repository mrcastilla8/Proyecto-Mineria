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
  partition: "no_aplica",
  sample_size: 3,
  limitations: ["SYNTHETIC_CONTRACT_TEST_ONLY"],
  provisional: true,
};

test.describe("MD4 Similitud semántica", () => {
  test("muestra estado no disponible honesto cuando backend responde 503", async ({ page }) => {
    await page.route("**/api/v1/md4/articulos*", async route => {
      await route.fulfill({
        status: 503,
        contentType: "application/json",
        body: JSON.stringify({
          error: {
            code: "module_unavailable",
            message: "Artefactos privados MD4 no configurados",
            fields: [],
          },
        }),
      });
    });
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
      await page.getByText(/Criterios de similitud/).first().click();
      await expect(page.getByText("Mismo tipo de producto: Shirt")).toBeVisible();

      const demoTab = page.getByRole("tab", { name: "Demostración" });
      await demoTab.focus();
      await page.keyboard.press("ArrowRight");
      await expect(page.getByRole("tab", { name: "Evaluación" })).toHaveAttribute("aria-selected", "true");
      await expect(page.getByText("Comparación de coincidencia de tipo en Top-5 (muestra de 150 artículos)")).toBeVisible();

      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
      expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze()).violations).toEqual([]);
    });
  }

  test("ignora respuesta demorada de A cuando el usuario selecciona B antes de recibirla", async ({ page }) => {
    await page.route("**/api/v1/md4/articulos*", async route => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            items: [
              {
                article_id: "0000000001",
                name: "Origen A Lento",
                product_type_name: "Shirt",
                color: "White",
                description: "Prenda A",
              },
              {
                article_id: "0000000006",
                name: "Origen B Rápido",
                product_type_name: "Trousers",
                color: "Black",
                description: "Prenda B",
              },
            ],
            total: 2,
            offset: 0,
            limit: 12,
          },
          metadata: SYNTHETIC_META,
        }),
      });
    });

    await page.route("**/api/v1/md4/similares", async route => {
      const payload = route.request().postDataJSON() as { article_id?: string };
      if (payload.article_id === "0000000001") {
        await new Promise(resolve => setTimeout(resolve, 600));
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
                    name: "Vecino Exclusivo de A",
                    product_type_name: "Shirt",
                    color: "Beige",
                    description: "Solo de A",
                  },
                  cosine: 0.91,
                },
              ],
            },
            metadata: { ...SYNTHETIC_META, unit: "similitud coseno [-1, 1]" },
          }),
        });
        return;
      }

      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            origin: "0000000006",
            neighbors: [
              {
                article: {
                  article_id: "0000000007",
                  name: "Vecino Exclusivo de B",
                  product_type_name: "Trousers",
                  color: "Khaki",
                  description: "Solo de B",
                },
                cosine: 0.88,
              },
            ],
          },
          metadata: { ...SYNTHETIC_META, unit: "similitud coseno [-1, 1]" },
        }),
      });
    });

    await page.goto("/similitud");
    await expect(page.getByText("Mostrando 1–2 de 2 artículos")).toBeVisible();

    // Lanza consulta lenta para A (0000000001) e inmediatamente cambia a B (0000000006) en el listado.
    await page.getByRole("button", { name: "Consultar 5 similares" }).click();
    await page.getByRole("button", { name: /0000000006/ }).last().click();
    await page.getByRole("button", { name: "Consultar 5 similares" }).click();

    await expect(page.getByText("Vecino Exclusivo de B")).toBeVisible();
    await page.waitForTimeout(800);
    await expect(page.getByText("Vecino Exclusivo de B")).toBeVisible();
    await expect(page.getByText("Vecino Exclusivo de A")).toHaveCount(0);
  });

  test("sincroniza catálogo y origen en búsquedas rápidas, página vacía y paginación sin mostrar vecinos de otro origen", async ({ page }) => {
    const page1Items = Array.from({ length: 12 }, (_, idx) => ({
      article_id: `00000001${String(idx + 1).padStart(2, "0")}`,
      name: idx === 0 ? "Prenda Inicial Uno" : `Prenda Página Uno ${idx + 1}`,
      product_type_name: "Shirt",
      color: "Black",
      description: `Descripción página 1 #${idx + 1}`,
    }));
    const page2Items = [
      {
        article_id: "0000000201",
        name: "Prenda Página Dos",
        product_type_name: "Trousers",
        color: "Blue",
        description: "Pantalón página 2",
      },
    ];
    const searchAlphaItem = {
      article_id: "0000000301",
      name: "Búsqueda Lenta Alfa",
      product_type_name: "Jacket",
      color: "Green",
      description: "Chaqueta alfa",
    };
    const searchBetaItem = {
      article_id: "0000000401",
      name: "Búsqueda Rápida Beta",
      product_type_name: "Dress",
      color: "Red",
      description: "Vestido beta",
    };

    await page.route("**/api/v1/md4/articulos*", async route => {
      const url = new URL(route.request().url());
      const q = (url.searchParams.get("q") ?? "").trim().toLowerCase();
      const offset = Number(url.searchParams.get("offset") ?? "0");

      if (q === "alfa") {
        await new Promise(resolve => setTimeout(resolve, 650));
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            data: { items: [searchAlphaItem], total: 1, offset: 0, limit: 12 },
            metadata: SYNTHETIC_META,
          }),
        });
        return;
      }

      if (q === "beta") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            data: { items: [searchBetaItem], total: 1, offset: 0, limit: 12 },
            metadata: SYNTHETIC_META,
          }),
        });
        return;
      }

      if (q === "vacio") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            data: { items: [], total: 0, offset: 0, limit: 12 },
            metadata: SYNTHETIC_META,
          }),
        });
        return;
      }

      const items = offset >= 12 ? page2Items : page1Items;
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: { items, total: 13, offset, limit: 12 },
          metadata: SYNTHETIC_META,
        }),
      });
    });

    await page.route("**/api/v1/md4/similares", async route => {
      const payload = route.request().postDataJSON() as { article_id?: string };
      if (payload.article_id === "0000000101") {
        await new Promise(resolve => setTimeout(resolve, 650));
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            data: {
              origin: "0000000101",
              neighbors: [
                {
                  article: {
                    article_id: "0000000901",
                    name: "Vecino Exclusivo Página Uno",
                    product_type_name: "Shirt",
                    color: "Black",
                    description: "Solo pertenece a 0000000101",
                  },
                  cosine: 0.92,
                },
              ],
            },
            metadata: { ...SYNTHETIC_META, unit: "similitud coseno [-1, 1]" },
          }),
        });
        return;
      }

      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            origin: payload.article_id ?? "0000000201",
            neighbors: [
              {
                article: {
                  article_id: "0000000902",
                  name: "Vecino Exclusivo Página Dos",
                  product_type_name: "Trousers",
                  color: "Blue",
                  description: "Solo pertenece a 0000000201",
                },
                cosine: 0.89,
              },
            ],
          },
          metadata: { ...SYNTHETIC_META, unit: "similitud coseno [-1, 1]" },
        }),
      });
    });

    // 1. Cargar catálogo inicial y verificar origen seleccionado.
    await page.goto("/similitud");
    await expect(page.getByText("Mostrando 1–12 de 13 artículos")).toBeVisible();
    await expect(page.getByText("ID 0000000101")).toBeVisible();

    // 5 y 6. Lanzar consulta lenta de similitud en página 1 y navegar inmediatamente a página 2.
    await page.getByRole("button", { name: "Consultar 5 similares" }).click();
    await page.getByRole("button", { name: "Siguiente" }).click();
    await expect(page.getByText("Mostrando 13–13 de 13 artículos")).toBeVisible();
    await expect(page.getByText("ID 0000000201")).toBeVisible();
    await page.waitForTimeout(800);
    await expect(page.getByText("Vecino Exclusivo Página Uno")).toHaveCount(0);
    await expect(page.getByText("ID 0000000201")).toBeVisible();

    // 2. Buscar un artículo diferente y comprobar listado y origen seleccionado.
    const searchInput = page.getByLabel("Nombre o article_id (10 dígitos)");
    await searchInput.fill("alfa");
    await page.getByRole("button", { name: "Buscar" }).click();
    await expect(page.getByText("ID 0000000301")).toBeVisible();
    await expect(page.getByText("Mostrando 1–1 de 1 artículos")).toBeVisible();

    // 3. Cambiar rápidamente entre dos búsquedas (primera lenta, segunda rápida).
    await searchInput.fill("alfa");
    await page.getByRole("button", { name: "Buscar" }).click();
    await searchInput.fill("beta");
    await page.getByRole("button", { name: "Buscar" }).click();
    await expect(page.getByText("ID 0000000401")).toBeVisible();
    await page.waitForTimeout(800);
    await expect(page.getByText("ID 0000000401")).toBeVisible();
    await expect(page.getByText("Búsqueda Lenta Alfa")).toHaveCount(0);

    // 4. Obtener página vacía tras tener un origen seleccionado.
    await searchInput.fill("vacio");
    await page.getByRole("button", { name: "Buscar" }).click();
    await expect(page.getByText("Sin artículos coincidentes")).toBeVisible();
    await expect(page.getByText("Ningún artículo seleccionado")).toBeVisible();
    await expect(page.getByText("ID 0000000401")).toHaveCount(0);
  });

  for (const size of [{ width: 1366, height: 768 }, { width: 1440, height: 900 }]) {
    test(`recorrido real extremo a extremo sin interceptar API ${size.width}x${size.height}`, async ({ page, request }) => {
      const healthRes = await request.get("http://127.0.0.1:8000/api/v1/health");
      const health = await healthRes.json();
      test.skip(!health?.modules?.md4?.available, "MD4 sin artefactos privados en este entorno");

      await page.setViewportSize(size);
      await page.goto("/similitud");
      await expect(page.getByText(/de 105[.,\s]?542 artículos/)).toBeVisible({ timeout: 15000 });

      await page.getByLabel("Nombre o article_id (10 dígitos)").fill("0503569028");
      await page.getByRole("button", { name: "Buscar" }).click();
      await expect(page.getByText("Mostrando 1–1 de 1 artículos")).toBeVisible({ timeout: 10000 });
      await page.getByRole("button", { name: /0503569028/ }).last().click();

      await page.getByRole("button", { name: "Consultar 5 similares" }).click();
      await expect(page.getByText("ID 0573605002")).toBeVisible({ timeout: 15000 });
      const loadedOriginImg = page.locator('img[src*="/api/md4/images/0503569028"]');
      await expect(loadedOriginImg).toBeVisible();
      await expect.poll(async () => loadedOriginImg.evaluate(el => (el as HTMLImageElement).complete && (el as HTMLImageElement).naturalWidth > 0)).toBe(true);
      await expect(page.getByText("Vecino similar")).toHaveCount(5);

      const demoTab = page.getByRole("tab", { name: "Demostración" });
      await demoTab.focus();
      await page.keyboard.press("ArrowRight");
      await expect(page.getByText("Comparación de coincidencia de tipo en Top-5 (muestra de 150 artículos)")).toBeVisible({ timeout: 10000 });
      const typeMatchChart = page.locator("section.panel", { hasText: "Coincidencia de tipo en Top-5 por modelo" });
      await expect(typeMatchChart).toBeVisible();
      await typeMatchChart.locator("details > summary").click();
      await expect(typeMatchChart.locator("table")).toContainText("SBERT");
      await expect(typeMatchChart.locator("table")).toContainText("LSA");
      await expect(typeMatchChart.locator("table")).toContainText("TF-IDF");
      await page.getByText("Ver métricas completas y fuentes").click();
      const summaryTable = page.getByRole("table", { name: /Métricas verificadas de recuperación top-5 por modelo/ });
      await expect(summaryTable.getByText("TCTipo@5 (mismo tipo)")).toHaveCount(3);

      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
      expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze()).violations).toEqual([]);
    });
  }
});
