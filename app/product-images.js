(function (global) {
  'use strict';

  function sourceFor(product) {
    if (!product) return '';
    return product.image_thumb_url || product.image_url || product.image || '';
  }

  function createPlaceholder(product, ownerDocument, options) {
    const placeholder = ownerDocument.createElement('div');
    placeholder.className = options.placeholderClass || 'product-image product-image-placeholder';
    placeholder.textContent = options.placeholderText || String(product?.name || 'ص').trim().slice(0, 1) || 'ص';
    return placeholder;
  }

  function createVisual(product, ownerDocument, options = {}) {
    const imageUrl = options.imageUrl === undefined ? sourceFor(product) : options.imageUrl;
    if (!imageUrl) return createPlaceholder(product, ownerDocument, options);

    const image = ownerDocument.createElement('img');
    image.className = options.imageClass || 'product-image';
    image.loading = 'lazy';
    image.decoding = 'async';
    image.alt = options.alt || '';
    image.addEventListener('error', () => {
      if (image.parentNode) image.replaceWith(createPlaceholder(product, ownerDocument, options));
    }, { once: true });
    image.src = imageUrl;
    return image;
  }

  global.CAESARProductImages = { sourceFor, createVisual };
}(window));
