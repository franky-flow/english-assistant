import { expect, test } from '@playwright/test'

const user = process.env.E2E_USER ?? ''
const password = process.env.E2E_PASSWORD ?? ''

test('login → write → practise a mistake → review it', async ({ page }) => {
  test.skip(!user || !password, 'set E2E_USER and E2E_PASSWORD (make smoke does)')

  await page.goto('/assistant/')
  await page.getByLabel('Username').fill(user)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: /^Hi, / })).toBeVisible()

  // Write: a real correction from the model (streamed), then a card from the first mistake.
  await page.goto('/assistant/write')
  await page.locator('textarea').fill('I am agree with you.')
  await page.getByRole('button', { name: 'Correct', exact: true }).click()
  // "Practise this" only appears on the final result (streamed or cached), never on the preview.
  const practise = page.getByRole('button', { name: 'Practise this' }).first()
  await expect(practise).toBeVisible({ timeout: 200_000 })
  await expect(page.locator('main')).toContainText('I agree') // the mistake card's correction
  await practise.click()
  await expect(page.getByText('In your deck').first()).toBeVisible()

  // Review: the new cloze card is due straight away.
  await page.goto('/assistant/review')
  await page.getByRole('button', { name: /Show answer/ }).click()
  await expect(page.getByText(/agree/).first()).toBeVisible()
  await page.getByRole('button', { name: /^Good/ }).click()
  await expect(page.getByText(/1 done/)).toBeVisible()
})
