import { readFileSync } from 'node:fs';
import { createHmac } from 'node:crypto';
import { expect, test } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
const fixture = JSON.parse(readFileSync(process.env.PERFORMANCE_FIXTURE, 'utf8'));
function otp(secret) {
  const bits = [...secret].map((c) => 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'.indexOf(c).toString(2).padStart(5, '0')).join('');
  const key = Buffer.from(bits.match(/.{8}/g).map((b) => parseInt(b, 2)));
  const counter = Buffer.alloc(8); counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000)));
  const h = createHmac('sha1', key).update(counter).digest();
  return ((h.readUInt32BE(h.at(-1) & 15) & 0x7fffffff) % 1000000).toString().padStart(6, '0');
}
async function login(browser, name) {
  const context = await browser.newContext({ baseURL: 'http://localhost:5193', viewport: { width: 1440, height: 1000 } });
  const page = await context.newPage();
  await page.goto('/login');
  await page.getByLabel('Work email').fill(`${name}@performance.test`);
  await page.getByLabel('Password', { exact: true }).fill(fixture.password);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  if (name === 'admin') {
    await page.getByLabel('Authenticator or recovery code').fill(otp(fixture.mfa));
    await page.getByRole('button', { name: 'Verify', exact: true }).click();
  }
  await expect(page).not.toHaveURL(/login|mfa/);
  return { context, page };
}
async function api(context, path, method = 'GET', data) {
  const csrf = (await context.cookies('http://localhost:5063')).find((c) => c.name === 'csrf_access_token')?.value;
  return context.request.fetch(`http://localhost:5063/api${path}`, { method, data, headers: csrf ? { 'X-CSRF-TOKEN': csrf } : {} });
}
async function settledGeometry(page) {
  return page.evaluate(async () => {
      const deadline = performance.now() + 3000;
      let last = '', stable = 0, measurement;
      while (performance.now() < deadline) {
        await new Promise(requestAnimationFrame);
        const main = document.querySelector('#main-content').getBoundingClientRect();
        measurement = { viewport: innerWidth, scroll: document.documentElement.scrollWidth, left: main.left, width: main.width };
        const signature = JSON.stringify(measurement);
        const moving = document.getAnimations().some((a) => a.playState === 'running' && a.effect?.getTiming().iterations !== Infinity);
        stable = signature === last && !moving ? stable + 1 : 0;
        last = signature;
        if (stable >= 3) return measurement;
      }
      throw new Error(`Layout did not settle: ${JSON.stringify(measurement)}`);
    });
}
test('real Flask/PostgreSQL administrator, employee, manager and HR review with responsive privacy checks', async ({ browser }) => {
  const runId = Date.now();
  const templateTitle = `Synthetic quarterly assessment ${runId}`;
  const cycleName = `Synthetic Quarter ${runId}`;
  const admin = await login(browser, 'admin');
  const errors = [];
  admin.page.on('pageerror', (e) => errors.push(e.message));
  await admin.page.goto('/performance');
  await admin.page.getByRole('button', { name: 'Administration', exact: true }).click();
  await admin.page.getByLabel('Title', { exact: true }).fill(templateTitle);
  await admin.page.getByLabel('Question', { exact: true }).nth(0).fill('Describe your achievement');
  await admin.page.getByLabel('Question', { exact: true }).nth(1).fill('Manager feedback');
  await admin.page.getByRole('button', { name: 'Save template draft', exact: true }).click();
  await admin.page.getByRole('button', { name: 'Preview saved template', exact: true }).click();
  await expect(admin.page.getByRole('region', { name: 'Assessment preview' })).toBeVisible();
  await admin.page.getByRole('button', { name: 'Publish template', exact: true }).click();
  await admin.page.getByLabel('Cycle name', { exact: true }).fill(cycleName);
  await expect(admin.page.getByLabel('Published template')).toContainText(templateTitle);
  const templates = (await (await api(admin.context, '/performance/templates')).json()).data.items;
  await admin.page.getByLabel('Published template').selectOption(templates.find((t) => t.state === 'published' && t.title === templateTitle).id);
  await admin.page.getByLabel('period start', { exact: true }).fill('2026-01-01');
  await admin.page.getByLabel('period end', { exact: true }).fill('2026-03-31');
  await admin.page.getByLabel('opens at (UTC)', { exact: true }).fill('2025-01-01T00:00');
  await admin.page.getByLabel('employee deadline (UTC)', { exact: true }).fill('2030-01-01T00:00');
  await admin.page.getByLabel('manager deadline (UTC)', { exact: true }).fill('2030-02-01T00:00');
  await admin.page.getByLabel('Employees (multiple selection)').selectOption(fixture.employees.employee);
  await admin.page.getByRole('button', { name: 'Save cycle draft', exact: true }).click();
  await admin.page.getByRole('button', { name: 'Preview cycle', exact: true }).click();
  await admin.page.getByRole('button', { name: 'Publish cycle', exact: true }).click();
  const manager = await login(browser, 'manager');
  const assigned = (await (await api(manager.context, '/performance/assignments?tasks=true')).json()).data.items.find((a) => a.name === cycleName);
  expect(assigned).toBeTruthy();
  await manager.page.goto(`/performance?assignment=${assigned.id}`);
  await manager.page.getByLabel('Manager feedback (required)').fill('Reviewed and confirmed synthetic results.');
  await manager.page.getByRole('button', { name: 'Save & Finish Later' }).click();
  await expect(manager.page.getByText('Assessment saved.', { exact: true })).toBeVisible();
  const privateView = (await (await api(admin.context, `/performance/assignments/${assigned.id}`)).json()).data;
  expect(privateView.responses).toEqual([]);
  await manager.page.getByRole('button', { name: 'Submit Assessment', exact: true }).click();
  await manager.page.getByRole('button', { name: 'Confirm Submission' }).click();
  await expect(manager.page.getByLabel('Manager feedback (required)')).toHaveCount(0);
  const employee = await login(browser, 'employee');
  await employee.page.goto('/tasks');
  await employee.page.getByRole('link', { name: new RegExp(cycleName) }).click();
  const assignment = (await (await api(employee.context, '/performance/assignments')).json()).data.items.find((a) => a.name === cycleName);
  await expect(employee.page.getByText('Automated deadline reminders are unavailable.', { exact: false })).toBeVisible();
  await employee.page.getByLabel('Describe your achievement (required)').fill('Delivered the synthetic performance project.');
  await employee.page.getByRole('button', { name: 'Save & Finish Later' }).click();
  await employee.page.reload();
  await expect(employee.page.getByLabel('Describe your achievement (required)')).toHaveValue('Delivered the synthetic performance project.');
  await employee.page.getByLabel('Describe your achievement (required)').focus();
  await employee.page.keyboard.press('Tab');
  await expect(employee.page.getByRole('button', { name: 'Save & Finish Later' })).toBeFocused();
  for (const width of [320, 390, 768, 1024, 1440, 1920]) {
    await employee.page.setViewportSize({ width, height: 1000 });
    const geometry = await settledGeometry(employee.page);
    expect(geometry.scroll, JSON.stringify(geometry)).toBeLessThanOrEqual(width + 1);
    await expect(employee.page.getByRole('button', { name: 'Submit Assessment', exact: true })).toBeVisible();
  }
  await employee.page.setViewportSize({ width: 390, height: 1000 });
  await settledGeometry(employee.page);
  await employee.page.screenshot({ path: '/tmp/hrmis-performance-mobile.png', fullPage: true });
  const axe = await new AxeBuilder({ page: employee.page }).analyze();
  expect(axe.violations.filter((v) => ['serious', 'critical'].includes(v.impact))).toEqual([]);
  await employee.page.getByRole('button', { name: 'Submit Assessment', exact: true }).click();
  await employee.page.getByRole('button', { name: 'Confirm Submission' }).click();
  await expect(employee.page.getByRole('status').filter({ hasText: /completed/ })).toBeVisible();
  const hr = await login(browser, 'hr');
  await hr.page.goto(`/performance?assignment=${assignment.id}`);
  await expect(hr.page.getByText('Reviewed and confirmed synthetic results.', { exact: true })).toBeVisible();
  await expect(hr.page.getByRole('button', { name: 'Submit Assessment', exact: true })).toHaveCount(0);
  await settledGeometry(hr.page);
  const desktopAxe = await new AxeBuilder({ page: hr.page }).analyze();
  expect(desktopAxe.violations.filter((v) => ['serious', 'critical'].includes(v.impact))).toEqual([]);
  const comparison = hr.page.getByRole('region', { name: 'Completed assessment comparison' });
  await expect(comparison.getByRole('heading', { name: 'Ready for HR Review' })).toBeVisible();
  const questionRow = comparison.locator('[data-comparison-row="question"]').first();
  await expect(questionRow).toBeVisible();
  const selfCell = questionRow.locator(':scope > div').nth(0);
  const managerCell = questionRow.locator(':scope > div').nth(1);
  await expect(selfCell).toBeVisible();
  await expect(managerCell).toBeVisible();
  for (const width of [320, 390, 768, 1024, 1440, 1920]) {
    await hr.page.setViewportSize({ width, height: 1000 });
    const geometry = await settledGeometry(hr.page);
    expect(geometry.scroll).toBeLessThanOrEqual(width + 1);
    const left = await selfCell.boundingBox();
    const right = await managerCell.boundingBox();
    expect(left).not.toBeNull();
    expect(right).not.toBeNull();
    if (width >= 768) {
      expect(Math.abs(left.y - right.y)).toBeLessThan(1);
      expect(right.x).toBeGreaterThan(left.x);
    } else {
      expect(right.y).toBeGreaterThanOrEqual(left.y + left.height - 1);
    }
  }
  await hr.page.setViewportSize({ width: 1440, height: 1000 });
  await hr.page.screenshot({ path: '/tmp/assessment-ux-local/comparison-desktop.png', fullPage: true });
  await hr.page.setViewportSize({ width: 390, height: 1000 });
  await hr.page.screenshot({ path: '/tmp/assessment-ux-local/comparison-mobile.png', fullPage: true });
  for (const endpoint of ['/employees', `/employees/${fixture.employees.employee}`, '/employees/org-chart', '/employees/org-chart?format=flat']) {
    const response = await api(admin.context, endpoint);
    expect(response.status()).toBe(200);
    const content = await response.text();
    expect(content).not.toContain('Delivered the synthetic performance project.');
    expect(content).not.toContain('Reviewed and confirmed synthetic results.');
    expect(content).not.toContain('goal_outcomes');
  }
  const outsider = await login(browser, 'outsider');
  expect((await api(outsider.context, `/performance/assignments/${assignment.id}`)).status()).toBe(404);
  expect((await api(employee.context, `/performance/assignments/${assignment.id}/manager/submit`, 'POST', { revision: 1, answers: {} })).status()).toBe(404);
  await admin.page.goto(`/org-chart?employee=${fixture.employees.employee}`);
  await admin.page.getByRole('link', { name: 'View employee profile' }).click();
  await expect(admin.page).toHaveURL(new RegExp(`/employees/${fixture.employees.employee}`));
  await admin.page.getByRole('tab', { name: /Performance/ }).click();
  await admin.page.getByRole('button', { name: 'Assessments', exact: true }).click();
  await expect(admin.page.getByText('Reviewed and confirmed synthetic results.', { exact: true })).toBeVisible();
  expect(errors).toEqual([]);
  for (const session of [admin, employee, manager, hr, outsider]) await session.context.close();
});
