import { expect, test } from '@playwright/test'

const AVISO =
  'Conteúdo informativo gerado por IA a partir de conversões automáticas; confira a fonte oficial e o Diário Oficial.'

test('fluxo demo: login, caso, análise, selo e painel de fontes', async ({ page }) => {
  await page.goto('/')
  await expect(page).toHaveURL(/\/login$/)

  await page.getByLabel('E-mail').fill('demo@fundamenta.local')
  await page.getByLabel('Senha').fill('demo-fundamenta')
  await page.getByRole('button', { name: 'Entrar' }).click()

  await page.getByText('Gestante — contrato de experiência').first().click()

  await expect(page.getByText('Questão 1')).toBeVisible()
  await expect(page.getByText(AVISO).first()).toBeVisible()

  await page.locator('button[data-selo]').first().click()
  await expect(page.getByRole('link', { name: /fonte oficial/ }).first()).toBeVisible()
})
