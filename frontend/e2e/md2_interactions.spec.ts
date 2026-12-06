import { expect, test } from "@playwright/test";

const MOCK_METADATA = {
  model: "FP-Growth / Apriori (ruleset congelado)",
  artifact_version: "md2-v1",
  source: "synthetic-e2e-interaction-test",
  sha256: "0".repeat(64),
  unit: "reglas de asociación categórica",
  period_start: "2018-09-20",
  period_end: "2020-06-30",
  partition: "desarrollo",
  sample_size: 81660,
  limitations: ["Prueba de interacción UI; no representa evidencia científica."],
  provisional: false,
};

test.describe("MD2 interacciones", () => {
  test.use({ viewport: { width: 1366, height: 768 } });

  test("filtros, selección de regla, cambio de métrica y pestaña evaluación", async ({ page }) => {
    await page.route("**/api/v1/md2/categorias*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: { product_type_names: ["Bikini top", "Dress", "Swimsuit", "Swimwear bottom"] },
          metadata: { ...MOCK_METADATA, unit: "categorías product_type_name" },
        }),
      });
    });

    await page.route("**/api/v1/md2/reglas/buscar", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: [
            {
              antecedent: ["Swimsuit", "Swimwear bottom"],
              consequent: ["Bikini top"],
              confidence: 0.8684,
              support: 0.00485,
              lift: 13.58,
            },
            {
              antecedent: ["Swimsuit", "Swimwear bottom"],
              consequent: ["Dress"],
              confidence: 0.2544,
              support: 0.00142,
              lift: 1.36,
            },
          ],
          metadata: MOCK_METADATA,
        }),
      });
    });

    await page.route("**/api/v1/md2/evaluacion", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            metrics: [
              {
                name: "Reglas congeladas persistentes en test",
                value: 20,
                metadata: { ...MOCK_METADATA, partition: "test", unit: "reglas (de 20)" },
              },
            ],
            notes: ["Nota de prueba: EVALUACION_INCOMPLETA por article_id."],
            series: [],
          },
          metadata: { ...MOCK_METADATA, partition: "test" },
        }),
      });
    });

    await page.goto("/asociaciones");

    await expect(page.getByText(/0[.,]485\s*%/).first()).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();

    await page.getByLabel("Filtrar categoría de prenda").fill("Swim");
    await expect(page.getByRole("button", { name: "Swimsuit", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Dress", exact: true })).toHaveCount(0);

    await page.getByRole("button", { name: "Swimsuit + Swimwear bottom → Dress" }).click();
    await expect(page.getByText(/0[.,]142\s*%/).first()).toBeVisible();

    await page.getByText("Ver gráfico comparativo de las 5 reglas").click();
    await page.getByRole("button", { name: "Confianza (%)" }).click();
    await expect(page.getByRole("heading", { name: /Comparación de confianza \(%\) en top reglas/i })).toBeVisible();

    await page.getByRole("button", { name: "Soporte (%)" }).click();
    await expect(page.getByRole("heading", { name: /Comparación de soporte \(%\) en top reglas/i })).toBeVisible();

    await page.getByRole("tab", { name: "Evaluación" }).click();
    await expect(page.getByText("Reglas evaluadas en test que se mantuvieron")).toBeVisible();
    await page.getByText("Ver estabilidad Jaccard, sensibilidad, umbrales y comparación metodológica").click();
    await expect(page.getByText(/EVALUACION_INCOMPLETA/)).toBeVisible();
  });
});
