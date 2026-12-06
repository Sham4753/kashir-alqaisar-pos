import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const html = fs.readFileSync(new URL('../app/setup.html', import.meta.url), 'utf8');
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(match => match[1]).join('\n');
const ids = [...html.matchAll(/\bid="([^"]+)"/g)].map(match => match[1]);
const tick = () => new Promise(resolve => setImmediate(resolve));

async function page(status, {clipboard = 'ok', fallback = false, statusFailure = false} = {}) {
  const nodes = new Map(ids.map(id => [id, {
    textContent: '', value: '', disabled: false, listeners: {},
    classList: {values: new Set(), add(value) {this.values.add(value)}, remove(value) {this.values.delete(value)}},
    addEventListener(type, listener) {this.listeners[type] = listener}
  }]));
  const requests = [], copied = [], selected = [];
  const nav = clipboard === 'missing' ? {} : {clipboard: {async writeText(text) {if (clipboard === 'denied') throw Error('denied'); copied.push(text)}}};
  const context = {
    document: {
      getElementById(id) {assert(nodes.has(id), `Unknown DOM id ${id}`); return nodes.get(id)},
      createRange() {return {selectNodeContents(node) {selected.push(node.textContent)}}},
      execCommand(command) {assert.equal(command, 'copy'); return fallback}
    },
    window: {getSelection() {return {removeAllRanges() {}, addRange() {}}}},
    navigator: nav, location: {href: ''},
    async fetch(path, options) {
      requests.push({path, options});
      if (path === '/api/setup/status') {
        if (statusFailure) throw Error('offline');
        return {ok: true, async json() {return status}};
      }
      return {ok: false, async json() {return {ok: false, error_code: context.errorCode}}};
    }
  };
  vm.runInNewContext(scripts, context, {filename: 'setup-inline.js'});
  await tick();
  return {nodes, context, copied, selected, requests, async click(id) {await nodes.get(id).listeners.click()}, async submit(id) {await nodes.get(id).listeners.submit({preventDefault() {}})}};
}

const newInstall = await page({setup_completed: false, machine_id: 'SYNTHETIC-DEVICE'});
assert.equal(newInstall.nodes.get('machineId').textContent, 'SYNTHETIC-DEVICE');
assert.equal(newInstall.nodes.get('copyMachineId').disabled, false);
await newInstall.click('copyMachineId');
assert.deepEqual(newInstall.copied, ['SYNTHETIC-DEVICE']);
assert.match(newInstall.nodes.get('copyMachineIdStatus').textContent, /تم نسخ/);

const messages = new Set();
for (const code of ['LICENSE_INVALID', 'LICENSE_MACHINE_MISMATCH', 'LICENSE_UNTRUSTED_KEY', 'LICENSE_TRUST_UNAVAILABLE']) {
  const screen = await page({setup_completed: true, license_valid: false, machine_id: 'SYNTHETIC-DEVICE', restaurant_name: '<script>not executed</script>', license_id: 'SYNTHETIC-ID', license_error_code: code});
  assert(screen.nodes.get('initialSetup').classList.values.has('hidden'));
  assert.equal(screen.nodes.get('reactivationRestaurant').textContent, '<script>not executed</script>');
  assert.equal(screen.context.location.href, '');
  messages.add(screen.nodes.get('reactivationError').textContent);
  await screen.click('copyReactivationMachineId');
  assert.deepEqual(screen.copied, ['SYNTHETIC-DEVICE']);
  screen.context.errorCode = code;
  screen.nodes.get('reactivationLicenseKey').value = ' v2.synthetic.token ';
  await screen.submit('reactivationForm');
  assert.equal(screen.requests.at(-1).path, '/api/license/reactivate');
  assert.equal(JSON.parse(screen.requests.at(-1).options.body).license_key, 'v2.synthetic.token');
  assert(messages.has(screen.nodes.get('reactivationError').textContent));
  newInstall.context.errorCode = code;
  await newInstall.submit('setupForm');
  assert.equal(newInstall.nodes.get('setupError').textContent, screen.nodes.get('reactivationError').textContent);
}
assert.equal(messages.size, 4, 'Each activation error needs a distinct diagnosis');

for (const clipboard of ['denied', 'missing']) {
  for (const fallback of [true, false]) {
    const screen = await page({setup_completed: false, machine_id: 'SYNTHETIC-DEVICE'}, {clipboard, fallback});
    await screen.click('copyMachineId');
    assert.deepEqual(screen.selected, ['SYNTHETIC-DEVICE']);
    assert.match(screen.nodes.get('copyMachineIdStatus').textContent, fallback ? /تم نسخ/ : /Ctrl\+C/);
  }
}
const failed = await page({}, {statusFailure: true});
assert.equal(failed.nodes.get('setupButton').disabled, true);
assert.match(failed.nodes.get('setupError').textContent, /تعذر تحميل/);
const noId = await page({setup_completed: false});
assert.equal(noId.nodes.get('copyMachineId').disabled, true);
const licensed = await page({setup_completed: true, license_valid: true, machine_id: 'SYNTHETIC-DEVICE'});
assert.equal(licensed.context.location.href, '/welcome.html');
for (const id of ['copyMachineId', 'copyReactivationMachineId']) assert.match(html, new RegExp(`id="${id}" type="button"`));
for (const id of ['copyMachineIdStatus', 'copyReactivationMachineIdStatus']) assert.match(html, new RegExp(`id="${id}" role="status" aria-live="polite"`));
console.log('Activation UI: new/reactivation, four diagnoses, copy/fallback, status failure, valid redirect passed (DOM stubs; no browser).');
