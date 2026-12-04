import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

for (const size of [
  { width: 1366, height: 768 },
  { width: 1440, height: 900 },
]) {
  test(`MD3 /pronostico accesible y consistente (${size.width}x${size.height})`, async ({
    page,
    request,
  }) => {
    await page.setViewportSize(size);
    const healthResp = await request.get("http://127.0.0.1:8000/api/v1/health");
    const health = await healthResp.json();
    const md3Available = Boolean(health?.modules?.md3?.available);

    await page.goto("/pronostico");
    await expect(page.getByRole("heading", { level: 1 })).toContainText("MD3");

    if (!md3Available) {
      await expect(page.getByText("Módulo MD3 no disponible")).toBeVisible();
    } else {
      await expect(
        page.getByRole("heading", { name: "Recuento diario histórico y pronóstico SARIMA a 7 días" }),
      ).toBeVisible();
      await expect(page.getByText("SARIMA(1,0,1)(0,1,1,7)").first()).toBeVisible();

      // Procedencias separadas para histórico (desarrollo) y pronóstico (test retrospectivo)
      await expect(
        page.getByRole("heading", { name: "Procedencia del histórico observado" }),
      ).toBeVisible();
      await expect(
        page.getByRole("heading", { name: "Procedencia del pronóstico SARIMA" }),
      ).toBeVisible();

      // Interacción analítica útil: cambiar rango visible sin volver a la pantalla de carga global
      await page.getByRole("button", { name: "Últimos 90 días" }).click();
      await expect(page.getByRole("button", { name: "Últimos 90 días" })).toHaveAttribute(
        "aria-pressed",
        "true",
      );
      await expect(
        page.getByText("Cargando serie histórica y pronóstico SARIMA"),
      ).toHaveCount(0);
      await expect(
        page.getByRole("heading", { name: "Recuento diario histórico y pronóstico SARIMA a 7 días" }),
      ).toBeVisible();

      // Verificar que la tabla de pronóstico a 7 días muestra valores reales de la API
      const forecastResp = await request.post("http://127.0.0.1:8000/api/v1/md3/pronosticar", {
        data: { horizon: 7 },
      });
      const forecastJson = await forecastResp.json();
      const firstForecast = forecastJson.data[0];
      const fmt2 = new Intl.NumberFormat("es-PE", { maximumFractionDigits: 2 });
      const forecastTable = page.locator("table", {
        hasText: "Salida del refit SARIMA_101_011_7",
      });
      await expect(forecastTable).toContainText(fmt2.format(firstForecast.value));

      // Navegación por pestañas Demostración -> Evaluación
      await page.getByRole("tab", { name: "Evaluación" }).click();
      await expect(
        page.getByRole("heading", { name: "1. Validación cronológica (criterio de selección v3)" }),
      ).toBeVisible();
      await expect(
        page.getByRole("heading", { name: "2. Reevaluación en test retrospectivo (descriptivo)" }),
      ).toBeVisible();
      await expect(
        page.getByRole("heading", { name: "3. Diagnóstico de autocorrelación residual (Ljung-Box)" }),
      ).toBeVisible();

      // Verificar que la gráfica de test retrospectivo incluye la serie observada real y datos reales en su tabla alternativa
      const evalResp = await request.get("http://127.0.0.1:8000/api/v1/md3/evaluacion");
      const evalJson = await evalResp.json();
      const testObsSeries = evalJson.data.series.find(
        (s: { name: string }) => s.name === "test_retrospectivo_sarima_observado",
      );
      const testSarimaSeries = evalJson.data.series.find(
        (s: { name: string }) => s.name === "test_retrospectivo_sarima_pronosticado",
      );
      const fmt3 = new Intl.NumberFormat("es-PE", { maximumFractionDigits: 3 });

      const testChartSection = page.locator("section.panel", {
        hasText: "Test retrospectivo: observado vs SARIMA y Naive",
      });
      await expect(
        testChartSection.getByRole("checkbox", { name: "Observado (test retrospectivo)" }),
      ).toBeVisible();
      await testChartSection.locator("details > summary").click();
      const testAltTable = testChartSection.locator("table");
      await expect(testAltTable).toContainText(testObsSeries.points[0].date);
      await expect(testAltTable).toContainText(fmt3.format(testObsSeries.points[0].value));
      await expect(testAltTable).toContainText(fmt3.format(testSarimaSeries.points[0].value));
      await expect(testAltTable).toContainText(testObsSeries.points[testObsSeries.points.length - 1].date);
    }

    expect(
      await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
    ).toBeTruthy();

    const axeResults = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
      .analyze();
    expect(axeResults.violations).toEqual([]);
  });
}
