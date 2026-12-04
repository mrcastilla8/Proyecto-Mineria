import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test("MD1 clasifica ambos perfiles reales y abre su evaluación", async ({ page, request }) => {
  test.setTimeout(60_000);
  const health = await request.get("/api/v1/health");
  const availability = await health.json();
  test.skip(!availability.modules?.md1?.available, "Requiere el paquete privado y verificado de MD1");
  await page.setViewportSize({ width: 1366, height: 768 });
  await page.goto("/segmentacion");
  const classify = page.getByRole("button", { name: "Clasificar perfil" });
  await expect(classify).toBeInViewport({ ratio: 1 });

  for (const [example, segment] of [["Caso A", 0], ["Caso B", 1]] as const) {
    await page.getByRole("button", { name: example, exact: true }).click();
    await classify.click();
    const result = page.getByRole("heading", { name: "Segmento asignado" }).locator("..");
    await expect(result.getByText("Segmento " + segment, { exact: true })).toBeVisible();
    await expect(result.getByText("Distancias euclidianas en espacio escalado")).toBeVisible();
  }
  await page.getByRole("spinbutton", { name: "Frecuencia (registros)" }).fill("0");
  await classify.click();
  await expect(page.getByRole("alert").filter({ hasText: "como mínimo uno" })).toBeVisible();
  expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze()).violations).toEqual([]);

  await page.getByRole("tab", { name: "Evaluación" }).click();
  await expect(page.getByRole("table", { name: "Métricas de test retenido" })).toBeVisible();
  await page.getByLabel("Métrica del gráfico").selectOption("ARI entre remuestreos");
  await expect(page.getByRole("heading", { name: "ARI entre remuestreos por modelo" })).toBeVisible();
  await expect(page.getByRole("table", { name: "ARI frente a RFM principal" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze()).violations).toEqual([]);
});

test("MD1 informa indisponibilidad sin mostrar perfiles de sustitución", async ({ page }) => {
  await page.route("**/api/v1/md1/**", route => route.fulfill({
    status: 503,
    json: { error: { code: "module_unavailable", message: "Módulo no disponible", fields: [] } },
  }));
  await page.goto("/segmentacion");
  await expect(page.getByRole("heading", { name: "Perfiles de segmentación no disponibles" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Clasificar perfil" })).toHaveCount(0);
});
