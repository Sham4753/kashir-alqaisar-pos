import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { JSDOM } from 'jsdom';

const helper = await readFile(new URL('../app/product-images.js', import.meta.url), 'utf8');
const index = await readFile(new URL('../app/index.html', import.meta.url), 'utf8');
const qrMenu = await readFile(new URL('../app/qr_menu.html', import.meta.url), 'utf8');

assert.match(index, /product-images\.js/);
assert.match(index, /CAESARProductImages\.sourceFor\(product\)/);
assert.match(index, /CAESARProductImages\.createVisual\(product,document/);
assert.match(qrMenu, /product-images\.js/);
assert.match(qrMenu, /CAESARProductImages\.sourceFor\(product\)/);

const dom = new JSDOM('<!doctype html><body><section id="products"></section></body>', {
  url: 'http://localhost/index.html',
  runScripts: 'outside-only'
});
const { window } = dom;
window.eval(helper);

const products = window.document.getElementById('products');
const migrated = { name: 'صنف مُرحّل', image_url: '/images/synthetic-product.webp' };
const migratedImageUrl = window.CAESARProductImages.sourceFor(migrated);
const migratedVisual = window.CAESARProductImages.createVisual(migrated, window.document, {
  imageUrl: migratedImageUrl,
  placeholderText: 'ص'
});
products.append(migratedVisual);
assert.equal(migratedVisual.tagName, 'IMG', 'image_url-only migrated products render an img');
assert.equal(migratedVisual.getAttribute('src'), '/images/synthetic-product.webp');
assert.equal(migratedVisual.loading, 'lazy');
assert.equal(migratedVisual.decoding, 'async');

migratedVisual.dispatchEvent(new window.Event('error'));
const failedImageFallback = products.firstElementChild;
assert.equal(failedImageFallback.tagName, 'DIV', 'failed image loads return to the placeholder');
assert.ok(failedImageFallback.classList.contains('product-image-placeholder'));
assert.equal(failedImageFallback.textContent, 'ص');

const noImage = { name: 'بلا صورة' };
const noImageVisual = window.CAESARProductImages.createVisual(noImage, window.document, {
  imageUrl: window.CAESARProductImages.sourceFor(noImage),
  placeholderText: 'ب'
});
assert.equal(noImageVisual.tagName, 'DIV', 'products without any image render the placeholder');
assert.ok(noImageVisual.classList.contains('product-image-placeholder'));
assert.equal(noImageVisual.textContent, 'ب');

console.log('Migrated product image rendering: all jsdom checks passed');
dom.window.close();
