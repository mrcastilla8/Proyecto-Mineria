import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { existsSync } from "node:fs";
const paths = ["/", "/segmentacion", "/asociaciones", "/pronostico", "/similitud"];
for (const size of [{ width: 1366, height: 768 }, { width: 1440, height: 900 }]) {
  test(`Cinco pantallas, teclado y accesibilidad ${size.width}x${size.height}`, async ({ page }) => {
    await page.setViewportSize(size);
    for (const [index, path] of paths.entries()) {
      await page.goto(path);
      await expect(page.getByRole("navigation", { name: "Navegación principal" }).getByRole("link")).toHaveCount(5);
      await expect(page.locator('[aria-current="page"]')).toHaveCount(1);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      const feature = ["home", "md1", "md2", "md3", "md4"][index];
      if (!existsSync(`src/features/${feature}/view.tsx`)) await expect(page.getByText("Demostración no disponible")).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
      expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze()).violations).toEqual([]);
    }
    await page.goto("/"); await page.keyboard.press("Tab");
    await expect(page.getByRole("link", { name: "Saltar al contenido" })).toBeFocused();
    await page.keyboard.press("Enter");
    await page.getByRole("link", { name: "01 Segmentación" }).focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/segmentacion/);
    await page.screenshot({ path: `../.runtime/platform-${size.width}.png`, fullPage: true });
  });
}
