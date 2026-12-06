/* CAESAR — local SVG line-icon collection. No network dependencies. */
(() => {
  'use strict';
  const paths = Object.freeze({
  "sale": "<path d=\"M4 4h16v16H4zM8 8h8M8 12h8M8 16h4\"/>",
  "receipt": "<path d=\"M6 3h12v18l-3-2-3 2-3-2-3 2V3zM9 8h6M9 12h6M9 16h4\"/>",
  "printer": "<path d=\"M6 9V3h12v6M6 18H4V10h16v8h-2M7 14h10v7H7zM17 11h.01\"/>",
  "cash": "<rect x=\"3\" y=\"6\" width=\"18\" height=\"13\" rx=\"2\"/><path d=\"M3 10h18M8 14h.01M12 14h5\"/>",
  "kitchen": "<path d=\"M5 3v7M8 3v7M5 7h3M8 3v18M15 3v8a3 3 0 0 0 6 0V3M18 14v7\"/>",
  "table": "<path d=\"M4 10h16v5H4zM7 15v6M17 15v6M8 10V6h8v4\"/>",
  "box": "<path d=\"M4 7h16v13H4zM7 7V5h10v2M8 11h8M8 15h5\"/>",
  "chart": "<path d=\"M4 20V10M10 20V4M16 20v-7M22 20H2\"/>",
  "users": "<circle cx=\"9\" cy=\"8\" r=\"3\"/><path d=\"M3 21v-2a6 6 0 0 1 12 0v2M16 5a3 3 0 0 1 0 6M19 21v-2a6 6 0 0 0-3-5.2\"/>",
  "settings": "<circle cx=\"12\" cy=\"12\" r=\"3\"/><path d=\"M19.4 15a1.7 1.7 0 0 0 .34 1.88l.06.06-2.18 2.18-.06-.06a1.7 1.7 0 0 0-1.88-.34 1.7 1.7 0 0 0-1.04 1.56V21h-3.08v-.08a1.7 1.7 0 0 0-1.04-1.56 1.7 1.7 0 0 0-1.88.34l-.06.06-2.18-2.18.06-.06A1.7 1.7 0 0 0 6.8 15a1.7 1.7 0 0 0-1.56-1.04H5v-3.08h.24A1.7 1.7 0 0 0 6.8 9.84 1.7 1.7 0 0 0 6.46 7.96l-.06-.06 2.18-2.18.06.06a1.7 1.7 0 0 0 1.88.34 1.7 1.7 0 0 0 1.04-1.56V4.5h3.08v.06a1.7 1.7 0 0 0 1.04 1.56 1.7 1.7 0 0 0 1.88-.34l.06-.06 2.18 2.18-.06.06a1.7 1.7 0 0 0-.34 1.88 1.7 1.7 0 0 0 1.56 1.04H21v3.08h-.04A1.7 1.7 0 0 0 19.4 15Z\"/>",
  "shield": "<path d=\"M12 3 20 6v5c0 5-3.4 8.2-8 10-4.6-1.8-8-5-8-10V6l8-3Z\"/><path d=\"m9 12 2 2 4-4\"/>",
  "eye": "<path d=\"M2.5 12s3.5-6 9.5-6 9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6Z\"/><circle cx=\"12\" cy=\"12\" r=\"2.5\"/>",
  "refresh": "<path d=\"M20 11a8 8 0 0 0-14.9-3.9L3 10M4 5v5h5M4 13a8 8 0 0 0 14.9 3.9L21 14M20 19v-5h-5\"/>",
  "plus": "<path d=\"M12 5v14M5 12h14\"/>",
  "lock": "<rect x=\"5\" y=\"10\" width=\"14\" height=\"11\" rx=\"2\"/><path d=\"M8 10V7a4 4 0 0 1 8 0v3\"/>",
  "download": "<path d=\"M12 3v12M7 10l5 5 5-5M5 21h14\"/>",
  "delete": "<path d=\"M4 7h16M10 11v6M14 11v6M9 7V4h6v3M6 7l1 14h10l1-14\"/>",
  "back": "<path d=\"m14 6-6 6 6 6M9 12h11\"/>",
  "search": "<circle cx=\"11\" cy=\"11\" r=\"7\"/><path d=\"m20 20-3.5-3.5\"/>",
  "food": "<path d=\"M4 11h16l-2 9H6zM6 11a6 6 0 0 1 12 0M9 4v2M15 4v2\"/>",
  "drink": "<path d=\"M6 4h12l-1 17H7zM8 8h8M10 2v2\"/>",
  "flame": "<path d=\"M12 22a7 7 0 0 0 7-7c0-4-3-6-4-10-2 2-2 4-2 5-2-2-3-4-3-7-4 4-5 8-5 12a7 7 0 0 0 7 7z\"/>",
  "leaf": "<path d=\"M20 4C9 4 4 8 4 15a5 5 0 0 0 5 5c7 0 11-5 11-16zM4 20l9-9\"/>",
  "orders": "<path d=\"M6 3h12v18l-3-2-3 2-3-2-3 2V3zM9 8h6M9 12h6M9 16h4\"/>",
  "tables": "<path d=\"M4 10h16v5H4zM7 15v6M17 15v6M8 10V6h8v4\"/>",
  "delivery": "<path d=\"M3 6h11v10H3zM14 10h4l3 3v3h-7zM7 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4M18 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4\"/>",
  "shift": "<circle cx=\"12\" cy=\"12\" r=\"8\"/><path d=\"M12 8v5l3 2\"/>",
  "note": "<path d=\"M4 5h16v14H4zM8 9h8M8 13h5\"/>",
  "all": "<path d=\"M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z\"/>",
  "sun": "<circle cx=\"12\" cy=\"12\" r=\"4\"/><path d=\"M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.4 1.4M17.6 17.6 19 19M5 19l1.4-1.4M17.6 6.4 19 5\"/>",
  "moon": "<path d=\"M20.5 14.2A8.5 8.5 0 0 1 9.8 3.5 8.5 8.5 0 1 0 20.5 14.2Z\"/>",
  "close": "<path d=\"m6 6 12 12M18 6 6 18\"/>",
  "undo": "<path d=\"m9 7-5 5 5 5M5 12h8a6 6 0 0 1 6 6v1\"/>",
  "hold": "<path d=\"M7 4v16M17 4v16\"/>",
  "list": "<path d=\"M4 6h16M4 12h16M4 18h10\"/>",
  "minus": "<path d=\"M5 12h14\"/>"
});
  const svg = (name, className = 'q-line-icon') => '<svg class="' + className + '" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' + (paths[name] || paths.box) + '</svg>';
  window.CAESARIcons = Object.freeze({paths, svg});
})();
