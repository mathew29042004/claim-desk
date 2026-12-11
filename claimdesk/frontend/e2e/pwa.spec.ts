import { expect, test } from '@playwright/test';

test('the app can be installed and opens without the network', async ({ page, context }) => {
  // the manifest is what lets a phone add ClaimDesk to the home screen
  const manifest = await (await page.request.get('/manifest.webmanifest')).json();
  expect(manifest.name).toBe('ClaimDesk');
  expect(manifest.display).toBe('standalone');

  await page.goto('/login');
  await page.evaluate(() => navigator.serviceWorker.ready);
  // wait until the worker has saved every app file listed in ngsw.json, not only
  // index.html, or the js may still be downloading when we go offline
  const files: string[] = await page.evaluate(async () => {
    const ngsw = await (await fetch('/ngsw.json')).json();
    return ngsw.assetGroups.find((group: { name: string }) => group.name === 'app').urls;
  });
  await expect
    .poll(
      () =>
        page.evaluate(async (urls) => {
          for (const url of urls) {
            if (!(await caches.match(url))) {
              return false;
            }
          }
          return true;
        }, files),
      { timeout: 15000 },
    )
    .toBe(true);

  // the app files come from the cache now, so the login page still opens offline
  await context.setOffline(true);
  await page.reload();
  await expect(page.getByRole('button', { name: 'Sign in' })).toBeVisible();
  await context.setOffline(false);
});
