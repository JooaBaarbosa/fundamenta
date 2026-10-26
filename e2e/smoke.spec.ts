import { expect, test } from '@playwright/test'

const AVISO =
  'Conteúdo informativo gerado por IA a partir de conversões automáticas; confira a fonte oficial e o Diário Oficial.'

test('fluxo demo: login, caso, análise, selo e painel de fontes', async ({ page }) => {
  await page.goto('/')
  await expect(page).toHaveURL(/\/login$/)

  await page.getByLabel('E-mail').fill('demo@fundamenta.local')
  await page.getByLabel('Senha').fill('demo-fundamenta')
  await page.getByRole('button', { name: 'Entrar' }).click()

  await page.getByText('Demonstração: gestante em contrato de experiência').first().click()

  await expect(page.getByRole('heading', { name: /Demonstração: gestante/ })).toBeVisible()
  await expect(page.getByText('Demonstração', { exact: true }).first()).toBeVisible()
  await expect(page.getByText('Questão 1:')).toBeVisible()
  await expect(page.getByText(/^\d+ citaç(ão|ões) · \d+ verificadas?/).first()).toBeVisible()
  await expect(page.getByText(AVISO).first()).toBeVisible()

  await page.locator('button[data-selo]').first().click()
  await expect(page.getByRole('link', { name: /fonte oficial/ }).first()).toBeVisible()

  await page.getByRole('link', { name: 'Política de privacidade' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Política de privacidade' })).toBeVisible()
})

test('termos de uso são públicos e linkados no login', async ({ page }) => {
  await page.goto('/login')
  await expect(page.getByText(/para advogados/).first()).toBeVisible()
  await page.getByRole('link', { name: 'Termos de uso' }).click()
  await expect(page).toHaveURL(/\/termos$/)
  await expect(page.getByRole('heading', { level: 1, name: 'Termos de uso' })).toBeVisible()
})
