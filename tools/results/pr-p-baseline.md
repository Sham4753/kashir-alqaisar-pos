# PR-P baseline performance benchmark

> Synthetic data only. Each run used a fresh temporary `CAESAR_VAULT_DIR`; no customer Vault was opened.

| Operation | 500 orders (ms) | 5,000 orders (ms) | 50,000 orders (ms) |
|---|---:|---:|---:|
| `add_product_api` | 10.69 | 81.919 | 830.965 |
| `api_menu` | 10.809 | 81.37 | 823.457 |
| `api_orders_full_list` | 6.805 | 54.951 | 533.892 |
| `api_orders_page_200` | 6.98 | 54.001 | 533.75 |
| `api_orders_page_200_offset` | 6.8 | 54.301 | 534.203 |
| `backup_force` | 93.986 | 895.477 | 9186.982 |
| `backup_periodic` | 52.308 | 353.081 | 3597.406 |
| `create_order_api` | 9.961 | 83.675 | 800.367 |
| `print_simulation_raster` | 87.052 | 160.165 | 893.815 |
| `save` | 60.623 | 560.364 | 5649.228 |

Slowest operation by median:
- 500 orders: `backup_force`
- 5,000 orders: `backup_force`
- 50,000 orders: `backup_force`
