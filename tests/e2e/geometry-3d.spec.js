import { expect, test } from '@playwright/test';

const model = {
  schema_version: 1,
  name: 'Poliedro 3D E2E',
  sense: 'max',
  objective: [1, 2, 3],
  variables: [
    { id: 'x1', domain: 'continuous', lower_bound: 0, upper_bound: null },
    { id: 'x2', domain: 'continuous', lower_bound: 0, upper_bound: null },
    { id: 'x3', domain: 'continuous', lower_bound: 0, upper_bound: null },
  ],
  constraints: [{ id: 'r1', coefficients: [1, 1, 1], operator: 'le', rhs: 10 }],
};

test('grafo 3D integra backend, camadas, vértices e navegação sem erros JS', async ({ page }, testInfo) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('/#/editor');
  await page.getByRole('tab', { name: 'Importar JSON' }).click();
  await page.getByRole('textbox', { name: 'Modelo JSON' }).fill(JSON.stringify(model));
  await page.getByRole('button', { name: 'Validar e pré-visualizar' }).click();
  await expect(page.getByText('Pré-visualização validada')).toBeVisible();
  await page.getByRole('button', { name: 'Aplicar formulação' }).click();
  const responsePromise = page.waitForResponse(resp =>
    resp.url().endsWith('/api/v1/geometry/3d') && resp.request().method() === 'POST');
  await page.goto('/#/results/graph');
  const response = await responsePromise;
  expect(response.status()).toBe(200);
  const data = await response.json();
  expect(data.status).toBe('feasible');
  expect(data.dimension).toBe(3);
  expect(data.vertices).toHaveLength(4);
  await expect(page.getByRole('heading', { name: 'Região viável 3D' })).toBeVisible();
  await expect(page.getByText('Vértices no recorte')).toBeVisible();
  await expect(page.locator('.geometry-3d__viewport')).toBeVisible();
  await page.locator('.geometry-3d__viewport').screenshot({ path: testInfo.outputPath('geometry-3d.png') });
  const viewport = page.locator('.geometry-3d__viewport');
  await viewport.scrollIntoViewIfNeeded();
  await viewport.hover();
  await page.mouse.wheel(0, -120);
  await page.getByRole('checkbox', { name: 'Arestas' }).uncheck();
  await expect(page.getByRole('checkbox', { name: 'Arestas' })).not.toBeChecked();
  await page.getByRole('button', { name: 'Restaurar vista' }).click();
  await page.getByText('Coordenadas dos vértices calculados').click();
  await expect(page.getByRole('cell', { name: '10' }).first()).toBeVisible();
  expect(errors).toEqual([]);
});
