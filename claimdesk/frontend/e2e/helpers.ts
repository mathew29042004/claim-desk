import { expect, Page } from '@playwright/test';

const password = process.env['CLAIMDESK_DEMO_PASSWORD'] ?? '';

export async function logIn(page: Page, name: string) {
  await page.goto('/login');
  await page.getByLabel('Email').fill(`${name}@example.com`);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('heading', { name: 'My claims' })).toBeVisible();
}

// a new file each run, the server refuses the same receipt twice
export function receiptFile(name: string) {
  return {
    name,
    mimeType: 'application/pdf',
    buffer: Buffer.from(`%PDF-1.4\n% receipt made at ${Date.now()} ${Math.random()}\n%%EOF\n`),
  };
}

// a tiny real png, like a photo of a bill. the extra bytes at the end make it new each run
const PNG =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==';

export function billPhoto(name: string) {
  return {
    name,
    mimeType: 'image/png',
    buffer: Buffer.concat([
      Buffer.from(PNG, 'base64'),
      Buffer.from(`${Date.now()} ${Math.random()}`),
    ]),
  };
}

// fills the new claim form, saves it and waits for the claim page
export async function newClaim(page: Page, title: string, lines: [string, string, string][]) {
  await page.getByRole('link', { name: 'New claim' }).click();
  await page.getByLabel('Title').fill(title);
  for (let i = 0; i < lines.length; i++) {
    if (i > 0) {
      await page.getByRole('button', { name: 'Add line' }).click();
    }
    const [category, description, amount] = lines[i];
    const line = page.locator('fieldset.line').nth(i);
    await line.getByRole('combobox', { name: 'Category' }).click();
    await page.getByRole('option', { name: category }).click();
    await line.getByLabel('Description').fill(description);
    await line.getByLabel('Amount (₹)').fill(amount);
  }
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByRole('heading', { name: title })).toBeVisible();
}
