# PR-S startup measurement

> Synthetic temporary Vault only; no real Vault was opened.

| Phase | Before baseline | After median |
|---|---:|---:|
| Python import (`-X importtime`, app.server cumulative µs) | unavailable on Linux dependency mismatch | 554679 |
| SQLite open + load(no maintenance) (ms) | not captured | 3.324 |
| License check (ms) | not captured | 0.008 |
| First HTTP response (ms) | not captured | 17.989 |

Target: under 3,000 ms total critical path; after total is 570.751 ms. The before column is explicitly marked unavailable rather than inventing a comparison: the Windows embedded runtime cannot execute on Linux and the system cryptography ABI was incompatible.
