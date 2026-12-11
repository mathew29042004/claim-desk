import { expect, Page, test } from '@playwright/test';
import { logIn } from './helpers';

test.use({ viewport: { width: 375, height: 800 } });

async function expectNoSideScroll(page: Page) {
  const extra = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(extra).toBe(0);
}

test('pages fit a phone', async ({ page }) => {
  await page.goto('/login');
  await expectNoSideScroll(page);
  await logIn(page, 'divya');
  await expectNoSideScroll(page);
  await page.getByRole('link', { name: 'New claim' }).click();
  await expect(page.getByLabel('Title')).toBeVisible();
  await expectNoSideScroll(page);
});

test('queues and payments fit a phone', async ({ browser }) => {
  const options = { viewport: { width: 375, height: 800 } };
  const arjun = await (await browser.newContext(options)).newPage();
  await logIn(arjun, 'arjun');
  await arjun.getByRole('link', { name: 'Team approvals' }).click();
  await expect(arjun.getByRole('heading', { name: 'Team approvals' })).toBeVisible();
  await expectNoSideScroll(arjun);

  const lakshmi = await (await browser.newContext(options)).newPage();
  await logIn(lakshmi, 'lakshmi');
  await lakshmi.getByRole('link', { name: 'Payments' }).click();
  await expect(lakshmi.getByRole('heading', { name: 'Payments and budgets' })).toBeVisible();
  await expectNoSideScroll(lakshmi);
});

test('the bell opens with the keyboard', async ({ page }) => {
  await logIn(page, 'divya');
  const bell = page.getByRole('button', { name: /^Notifications/ });
  for (let i = 0; i < 12; i++) {
    await page.keyboard.press('Tab');
    if (await bell.evaluate((element) => element === document.activeElement)) {
      break;
    }
  }
  await expect(bell).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('menu')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('menu')).toHaveCount(0);
});
