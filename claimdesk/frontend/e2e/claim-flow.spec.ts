import { expect, test } from '@playwright/test';
import { billPhoto, logIn, receiptFile } from './helpers';

test('one claim from draft to paid across three roles', async ({ browser }) => {
  const title = `Client visit Mumbai ${Date.now()}`;
  const divya = await (await browser.newContext()).newPage();
  const arjun = await (await browser.newContext()).newPage();
  const lakshmi = await (await browser.newContext()).newPage();

  // employee: draft with two lines, the total is above ₹25,000
  await logIn(divya, 'divya');
  await divya.getByRole('link', { name: 'New claim' }).click();
  await divya.getByLabel('Title').fill(title);
  await divya.getByLabel('Description').fill('Flight to Mumbai');
  await divya.getByLabel('Amount (₹)').fill('24000');
  await divya.getByRole('button', { name: 'Add line' }).click();
  const second = divya.locator('fieldset.line').nth(1);
  await second.getByRole('combobox', { name: 'Category' }).click();
  await divya.getByRole('option', { name: 'Meals' }).click();
  await second.getByLabel('Description').fill('Dinner with the client');
  await second.getByLabel('Amount (₹)').fill('1100.50');
  await expect(divya.getByTestId('total')).toHaveText('₹25,100.50');
  await expect(divya.getByText(/finance will approve it after your manager/)).toBeVisible();
  // the flight bill is attached right in the form, the dinner one is forgotten
  await divya.getByLabel('Bill for line 1').setInputFiles(receiptFile('flight.pdf'));
  await expect(divya.getByText('flight.pdf')).toBeVisible();
  await divya.getByRole('button', { name: 'Save' }).click();
  await expect(divya.getByRole('heading', { name: title })).toBeVisible();
  await expect(divya.locator('.page-title app-status-label')).toHaveText('Draft');
  await expect(divya.getByRole('button', { name: 'View receipt flight.pdf' })).toBeVisible();

  // submit is refused until every needed bill is there, a photo can be added on this page too
  await divya.getByRole('button', { name: 'Submit' }).click();
  await expect(divya.getByRole('alert')).toContainText('receipt');
  await divya
    .getByLabel('Receipt for Dinner with the client')
    .setInputFiles(billPhoto('dinner.png'));
  await expect(divya.getByRole('button', { name: 'View receipt dinner.png' })).toBeVisible();
  await divya.getByRole('button', { name: 'Submit' }).click();
  await expect(divya.locator('.page-title app-status-label')).toHaveText('Waiting for manager');

  // manager: approves, it goes on to finance
  await logIn(arjun, 'arjun');
  await arjun.getByRole('link', { name: 'Team approvals' }).click();
  const arjunRow = arjun.getByRole('row').filter({ hasText: title });
  await arjunRow.getByRole('button', { name: 'Approve' }).click();
  await expect(arjun.getByRole('dialog')).toContainText('finance approves it next');
  await arjun.getByRole('dialog').getByRole('button', { name: 'Approve' }).click();
  await expect(arjunRow).toHaveCount(0);

  // the employee's page changes without a reload
  await expect(divya.locator('.page-title app-status-label')).toHaveText('Waiting for finance');

  // finance: looks at the receipt, approves, then pays
  await logIn(lakshmi, 'lakshmi');
  await lakshmi.getByRole('link', { name: 'Payments' }).click();
  const budgetRow = lakshmi.locator('[data-dept="Engineering"]');
  await expect(budgetRow).toBeVisible();
  const usedBefore = await budgetRow.locator('.used').innerText();

  await lakshmi.getByRole('link', { name: 'Finance approvals' }).click();
  const financeRow = lakshmi.getByRole('row').filter({ hasText: title });
  await financeRow.getByRole('link', { name: title }).click();
  // the bills open on screen before approving
  await lakshmi.getByRole('button', { name: 'View receipt dinner.png' }).click();
  await expect(
    lakshmi.getByRole('dialog').getByRole('img', { name: 'Receipt photo' }),
  ).toBeVisible();
  await lakshmi.getByRole('dialog').getByRole('button', { name: 'Close' }).click();
  await lakshmi.getByRole('button', { name: 'View receipt flight.pdf' }).click();
  await expect(lakshmi.getByTitle('Receipt PDF')).toBeVisible();
  const download = lakshmi.waitForEvent('download');
  await lakshmi.getByRole('dialog').getByRole('link', { name: 'Download' }).click();
  expect((await download).suggestedFilename()).toBe('flight.pdf');
  await lakshmi.getByRole('dialog').getByRole('button', { name: 'Close' }).click();
  await expect(lakshmi.getByRole('dialog')).toHaveCount(0);
  await lakshmi.getByRole('button', { name: 'Back' }).click();
  await financeRow.getByRole('button', { name: 'Approve' }).click();
  await lakshmi.getByRole('dialog').getByRole('button', { name: 'Approve' }).click();
  await expect(financeRow).toHaveCount(0);
  await expect(divya.locator('.page-title app-status-label')).toHaveText('Approved');

  await lakshmi.getByRole('link', { name: 'Payments' }).click();
  await expect(budgetRow.locator('.used')).not.toHaveText(usedBefore);
  const payRow = lakshmi
    .getByRole('table', { name: 'Ready to pay' })
    .getByRole('row')
    .filter({ hasText: title });
  await payRow.getByRole('button', { name: 'Mark paid' }).click();
  await lakshmi.getByRole('dialog').getByRole('button', { name: 'Pay' }).click();
  await expect(payRow).toHaveCount(0);
  await expect(lakshmi.getByRole('table', { name: 'Recently paid' })).toContainText(title);

  // the employee sees it paid, and the bell has the news
  await expect(divya.locator('.page-title app-status-label')).toHaveText('Paid');
  const snackBar = divya.locator('mat-snack-bar-container').filter({ hasText: 'was paid' });
  await expect(snackBar).toBeVisible();
  const bell = divya.getByRole('button', { name: /^Notifications/ });
  await expect(bell).not.toHaveAccessibleName('Notifications, 0 unread');
  await bell.click();
  await expect(divya.getByRole('menu')).toContainText(title);
  await divya.keyboard.press('Escape');
  await expect(bell).toHaveAccessibleName('Notifications, 0 unread');
});
