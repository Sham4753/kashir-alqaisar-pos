import fs from 'node:fs';
import assert from 'node:assert/strict';

const root = new URL('../app/', import.meta.url);
const js = fs.readFileSync(new URL('navigation.js', root), 'utf8');
const css = fs.readFileSync(new URL('navigation.css', root), 'utf8');
assert.match(js, /id: 'closing'/);
assert.match(js, /id: 'accounts'/);
assert.match(js, /id: 'staff'/);
assert.match(js, /id: 'menu'/);
assert.match(js, /roleAllowed/);
assert.match(js, /aria-current/);
assert.match(css, /\.caesar-center-tabs/);
assert.match(css, /\.caesar-page-tabs/);
for (const page of ['index.html', 'dashboard.html', 'shift.html', 'daily_guide.html', 'analytics.html', 'debts.html', 'expenses.html', 'raw_materials.html', 'employees.html', 'attendance.html', 'menu_manager.html', 'manager_ops.html']) {
  const html = fs.readFileSync(new URL(page, root), 'utf8');
  assert.match(html, /data-caesar-navigation/);
  assert.match(html, /navigation\.js/);
  assert.match(html, /navigation\.css/);
}
console.log('navigation DOM contract: ok');
