# BSP identity assets

`bsp-logo.png` is the unmodified 118×118 PNG downloaded on 1 December 2026 from the [official BSP Store asset](https://bspstore.bsp.gov.ph/wp-content/uploads/2022/11/bsp-logo.png). SHA-256: `d0f3e3c58f6ab6a0b92e1363559f67659bd430af97d448d6626db61cafb65b16`.

Provenance: [BSP Store attachment page](https://bspstore.bsp.gov.ph/bsp-logo-2/) and [official BSP seal page](https://www.bsp.gov.ph/Pages/AboutTheBank/SealCharterAndHistory/TheBSPSeal.aspx). This retained PNG supplies the favicon.

The overnight increment selects two actual user-supplied files from the original checkout's untracked `comms/` directory. The originals remain untouched; only these selected copies are tracked and served:

| Application asset | Supplied filename | Dimensions | SHA-256 |
| --- | --- | --- | --- |
| `bsp-seal-2020.png` | `Bangko_Sentral_ng_Pilipinas_2020_logo.png` | 855×855 RGBA | `c08d6a7280e6be21bafedf051f706b97fce0212235940bc02cbc30301fe7d9f7` |
| `bsp-letterhead.jpeg` | `bsp-logo.jpeg` | 715×429 RGB | `c4fe43fae4335365221b81c0ed944b7ec5d5457efc730bee4e12c4149dcbc24c` |

The square seal appears in the entry view and shared shell; the JPEG is embedded in saved communication HTML so it opens offline. Both preserve their artwork and aspect ratio. The supplier's upstream provenance beyond those filenames is unverified. Neither was generated, traced, recolored or altered. Selected assets are included by the existing Docker `COPY app/ ./app/`; the raw `comms/` directory is excluded and never served. Branding identifies the institution in a synthetic demonstration and does not imply BSP production approval. Application navy/gold tokens are proposed UI choices, not official brand standards.

Generic navigation SVGs in `../icons/sprite.svg` are a consistent application icon set and do not depict or modify the seal.
