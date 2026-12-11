import { expect, test } from '@playwright/test';
import { logIn, newClaim } from './helpers';

test('the manager returns a claim and the employee fixes it', async ({ browser }) => {
  const title = `Team lunch ${Date.now()}`;
  const karthik = await (await browser.newContext()).newPage();
  const arjun = await (await browser.newContext()).newPage();

  // meals up to ₹500 need no receipt
  await logIn(karthik, 'karthik');
  await newClaim(karthik, title, [['Meals', 'Lunch with the new joiner', '450']]);
  await karthik.getByRole('button', { name: 'Submit' }).click();
  await expect(karthik.locator('.page-title app-status-label')).toHaveText('Waiting for manager');

  await logIn(arjun, 'arjun');
  await arjun.getByRole('link', { name: 'Team approvals' }).click();
  const row = arjun.getByRole('row').filter({ hasText: title });
  await row.getByRole('button', { name: 'Return' }).click();
  const dialog = arjun.getByRole('dialog');
  await dialog.getByLabel(/Note for/).fill('Write the restaurant name');
  await dialog.getByRole('button', { name: 'Return' }).click();
  await expect(row).toHaveCount(0);

  await expect(karthik.locator('.page-title app-status-label')).toHaveText('Returned');
  await expect(karthik.getByRole('note')).toContainText('Write the restaurant name');
  await karthik.getByRole('link', { name: 'Edit' }).click();
  await expect(karthik.getByLabel('Title')).toHaveValue(title);
  await karthik.getByLabel('Description').fill('Lunch with the new joiner at Saravana Bhavan');
  await karthik.getByRole('button', { name: 'Save' }).click();
  await expect(karthik.getByText('Saravana Bhavan')).toBeVisible();
  await karthik.getByRole('button', { name: 'Submit' }).click();
  await expect(karthik.locator('.page-title app-status-label')).toHaveText('Waiting for manager');
  await expect(row).toHaveCount(1);
});

test('an employee cannot open the approval pages', async ({ page }) => {
  await logIn(page, 'priya');
  await expect(page.getByRole('link', { name: 'Team approvals' })).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'Payments' })).toHaveCount(0);
  await page.goto('/payments');
  await expect(page.getByRole('heading', { name: 'My claims' })).toBeVisible();
});
