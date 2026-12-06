import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import path from "node:path";
import type { components } from "../src/lib/api-schema";

const requireReal = process.env.HM_MD1_REQUIRE_REAL === "1";
const privateRoot = process.env.HM_ARTIFACT_ROOT;

test("MD1 clasifica ambos perfiles reales y abre su evaluación", async ({ page, request }) => {
  test.setTimeout(60_000);
  const health = await request.get("/api/v1/health");
  const availability = await health.json();
  if (requireReal) expect(availability.modules?.md1?.available, "La auditoría exige el paquete privado").toBe(true);
  test.skip(!availability.modules?.md1?.available, "Requiere el paquete privado y verificado de MD1");
  const evaluationResponse = await request.get("/api/v1/md1/evaluacion");
  expect(evaluationResponse.status()).toBe(200);
  const metrics: components["schemas"]["Metric"][] = (await evaluationResponse.json()).data.metrics;
  const profiles = (await (await request.get("/api/v1/md1/perfiles")).json()).data;
  await page.setViewportSize({ width: 1366, height: 768 });
  await page.goto("/segmentacion");
  const classify = page.getByRole("button", { name: "Clasificar perfil" });
  await expect(classify).toBeInViewport({ ratio: 1 });

  for (const [example, segment] of [["Caso A", 0], ["Caso B", 1]] as const) {
    await page.getByRole("button", { name: example, exact: true }).click();
    await expect(page.getByText("Representantes reales anónimos")).toBeVisible();
    const prefix = example + " · ";
    const source = metrics.filter(metric => metric.name.startsWith(prefix)
      && metric.metadata.source === "md1/md1_representantes_anonimos.csv");
    expect(source).toHaveLength(3);
    const rfm = Object.fromEntries(source.map(metric => [metric.name.slice(prefix.length), metric.value]));
    expect(rfm).not.toEqual(profiles[segment].medians);
    const pending = page.waitForResponse(response => response.url().endsWith("/api/v1/md1/segmentar"));
    await classify.click();
    const response = await pending;
    expect(response.status()).toBe(200);
    expect(response.request().postDataJSON()).toEqual(rfm);
    const assignment = (await response.json()).data;
    expect(assignment.segment).toBe(segment);
    const result = page.getByRole("heading", { name: "Segmento asignado" }).locator("..");
    await expect(result.getByText("Segmento " + segment, { exact: true })).toBeVisible();
    await expect(result.getByText(/las medianas del test indican actividad/)).toBeVisible();
    await result.getByText("Ver distancias euclidianas y procedencia técnica").click();
    await expect(result.getByText("Distancias euclidianas en espacio escalado")).toBeVisible();
    for (const distance of assignment.distances) {
      const box = result.getByText("Al centro " + distance.segment).locator("..");
      const button = box.getByRole("button");
      await button.focus();
      await expect(page.getByRole("tooltip")).toContainText(String(distance.scaled_distance));
      await button.press("Enter");
      await expect(button).toHaveText(String(distance.scaled_distance));
      await button.press("Escape");
      expect(await button.evaluate(el => el.clientHeight < 2 * parseFloat(getComputedStyle(el).lineHeight))).toBeTruthy();
    }
    await page.getByRole("heading", { name: "Segmento asignado" }).click();
    if (requireReal && privateRoot) {
      await page.screenshot({ path: path.join(privateRoot, "md1", "auditoria", `caso-${segment}.png`), fullPage: true });
    }
  }
  const comparison = page.getByRole("region", { name: "Medianas de los segmentos" });
  const amount = comparison.getByRole("button").first();
  await amount.hover();
  await expect(page.getByRole("tooltip")).toContainText(String(profiles[0].medians.valor_agregado_price));
  await amount.click();
  await expect(amount).toHaveText(String(profiles[0].medians.valor_agregado_price));
  await page.getByRole("spinbutton", { name: "Registros de artículos (frecuencia)" }).fill("0");
  await classify.click();
  await expect(page.getByRole("alert").filter({ hasText: "como mínimo uno" })).toBeVisible();
  expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze()).violations).toEqual([]);

  await page.getByRole("tab", { name: "Evaluación" }).click();
  await expect(page.getByRole("table", { name: "Métricas de test retenido" })).toBeVisible();
  await page.getByLabel("Métrica del gráfico").selectOption("ARI entre remuestreos");
  await expect(page.getByRole("heading", { name: "ARI entre remuestreos por modelo" })).toBeVisible();
  await page.getByText("Ver pruebas de sensibilidad de la preparación y fuente").click();
  await expect(page.getByRole("table", { name: "ARI frente a RFM principal" })).toBeVisible();
  await expect(page.getByText(/El CSV no declara la partición/)).toBeVisible();
  await page.getByLabel("Métrica de sensibilidad").selectOption("Silueta en el espacio RFM principal");
  await expect(page.getByRole("table", { name: "Silueta en el espacio RFM principal" })).toBeVisible();
  if (requireReal && privateRoot) {
    await page.screenshot({ path: path.join(privateRoot, "md1", "auditoria", "evaluacion.png"), fullPage: true });
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze()).violations).toEqual([]);
});

test("MD1 evita ofrecer medianas si faltan los representantes", async ({ page }) => {
  await page.route("**/api/v1/md1/evaluacion", async route => {
    const response = await route.fetch();
    if (!response.ok()) return route.fulfill({ response });
    const json = await response.json();
    json.data.metrics = json.data.metrics.filter((metric: { name: string }) => !metric.name.startsWith("Caso "));
    await route.fulfill({ response, json });
  });
  await page.goto("/segmentacion");
  await expect(page.getByRole("heading", { name: "Perfiles de segmentación no disponibles" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Caso A" })).toHaveCount(0);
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
