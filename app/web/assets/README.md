# Shared look with the main prototype

These files are copied unchanged from the main prototype (branch `main`, commit a1b6e76), so this screen looks like the BSP supervisory workspace there:

| Here | From main | SHA-256 |
| --- | --- | --- |
| `brand/bsp-seal-2020.png` | `app/assets/brand/bsp-seal-2020.png` | `c08d6a7280e6be21bafedf051f706b97fce0212235940bc02cbc30301fe7d9f7` |
| `brand/bsp-logo.png` | `app/assets/brand/bsp-logo.png` | `d0f3e3c58f6ab6a0b92e1363559f67659bd430af97d448d6626db61cafb65b16` |
| `icons/sprite.svg` | `app/assets/icons/sprite.svg` | |
| `../bsp/styles.css` | `app/styles.css` (without the import of `about.css`) | |
| `../bsp/assessment.css` | `app/assessment.css` | |

Provenance of the BSP seal and logo is recorded in the main repository's `app/assets/brand/README.md`. Branding identifies the institution in a synthetic demonstration and does not imply BSP production approval; the navy and gold tokens are the main prototype's proposed UI choices, not official brand standards. Screen-specific rules live in `../app.css` and use the same tokens.
