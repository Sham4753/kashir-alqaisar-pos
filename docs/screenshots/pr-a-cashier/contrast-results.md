# Rendered WCAG AA contrast audit

Aggregate node results: **{'pass': 244, 'manual-review': 3, 'exempt-disabled': 7, 'fail': 8}**

Normal text: **4.5:1**. Large text: **3:1** (at least 24 CSS px normal, or 18⅔ CSS px and weight ≥700). Actionable SVG fills/strokes: **3:1**. Inactive/disabled controls are explicitly exempt, not counted as passes. Transparent foreground/background colors are alpha-composited through computed ancestor backgrounds onto the browser canvas.

The audit checks viewport-intersecting text ranges/control values/placeholders and actionable SVG icon shapes, using hit testing to exclude occluded text. Unsupported background images/gradients, filters, group opacity, blend modes or painted pseudo-elements are **manual-review**, never pass. It is not a complete WCAG certification and does not certify raster glyphs, generic control boundaries, hover/focus states or overlapping sibling paint.

| Capture | Pass | Fail | Disabled exempt | Manual review |
|---|---:|---:|---:|---:|
| `index--default--light--1366x768` | 96 | 0 | 5 | 1 |
| `index--default--light--390x844` | 60 | 0 | 0 | 1 |
| `raw_materials--default--light--1366x768` | 56 | 5 | 1 | 1 |
| `raw_materials--default--light--390x844` | 32 | 3 | 1 | 0 |

## Failing samples

All results, including passes/exemptions/manual-review reasons, are preserved in JSON.

### raw_materials--default--light--1366x768

| Element | Text/icon | Ratio | Required | Foreground / background |
|---|---|---:|---:|---|
| `body.bg-gray-100.min-h-screen > div.caesar-center-navigation:nth-of-type(1) > div.caesar-center-tabs:nth-of-type(1) > a.caesar-center-tab:nth-of-type(1) > span.caesar-center-icon:nth-of-type(1)` | ا | 1.000 | 4.5 | `rgb(17, 17, 17)` / `rgba(17,17,17,1.000)` |
| `body.bg-gray-100.min-h-screen > div.caesar-center-navigation:nth-of-type(1) > div.caesar-center-tabs:nth-of-type(1) > a.caesar-center-tab:nth-of-type(2) > span.caesar-center-icon:nth-of-type(1)` | ا | 1.000 | 4.5 | `rgb(17, 17, 17)` / `rgba(17,17,17,1.000)` |
| `body.bg-gray-100.min-h-screen > div.caesar-center-navigation:nth-of-type(1) > div.caesar-center-tabs:nth-of-type(1) > a.caesar-center-tab:nth-of-type(3) > span.caesar-center-icon:nth-of-type(1)` | ا | 1.000 | 4.5 | `rgb(17, 17, 17)` / `rgba(17,17,17,1.000)` |
| `body.bg-gray-100.min-h-screen > div.caesar-center-navigation:nth-of-type(1) > div.caesar-center-tabs:nth-of-type(1) > a.caesar-center-tab.is-active:nth-of-type(4) > span:nth-of-type(2)` | المنيو والمخزون | 1.058 | 4.5 | `rgb(17, 17, 17)` / `rgba(15,23,42,1.000)` |
| `body.bg-gray-100.min-h-screen > div.caesar-center-navigation:nth-of-type(1) > div.caesar-center-tabs:nth-of-type(1) > a.caesar-center-tab:nth-of-type(5) > span.caesar-center-icon:nth-of-type(1)` | ا | 1.000 | 4.5 | `rgb(17, 17, 17)` / `rgba(17,17,17,1.000)` |

### raw_materials--default--light--390x844

| Element | Text/icon | Ratio | Required | Foreground / background |
|---|---|---:|---:|---|
| `body.bg-gray-100.min-h-screen > div.caesar-center-navigation:nth-of-type(1) > div.caesar-center-tabs:nth-of-type(1) > a.caesar-center-tab:nth-of-type(1) > span.caesar-center-icon:nth-of-type(1)` | ا | 1.000 | 4.5 | `rgb(17, 17, 17)` / `rgba(17,17,17,1.000)` |
| `body.bg-gray-100.min-h-screen > div.caesar-center-navigation:nth-of-type(1) > div.caesar-center-tabs:nth-of-type(1) > a.caesar-center-tab:nth-of-type(2) > span.caesar-center-icon:nth-of-type(1)` | ا | 1.000 | 4.5 | `rgb(17, 17, 17)` / `rgba(17,17,17,1.000)` |
| `body.bg-gray-100.min-h-screen > div.caesar-center-navigation:nth-of-type(1) > div.caesar-center-tabs:nth-of-type(1) > a.caesar-center-tab:nth-of-type(3) > span.caesar-center-icon:nth-of-type(1)` | ا | 1.000 | 4.5 | `rgb(17, 17, 17)` / `rgba(17,17,17,1.000)` |

