# Pipeline Algorithm & Execution Flow

## Overview
The Doodleberry daily automation executes a deterministic 5-stage ETL (Extract, Transform, Load) loop across `N = 4` product niches on each scheduled or manual run.

---

## Step-by-Step Algorithm

### Stage 1: Authentication & Channel Discovery
1. Resolve the Shopify Admin API token:
   - If `SHOPIFY_ADMIN_TOKEN` is set in environment secrets, use it directly.
   - Otherwise, execute an HTTP `POST` to `/admin/oauth/access_token` using `SHOPIFY_CLIENT_ID` and `SHOPIFY_CLIENT_SECRET` (`grant_type=client_credentials`).
2. Query Shopify GraphQL `publications(first: 10)` to retrieve the `publicationId` matching `"Online Store"` so newly created products are immediately visible on `doodleberry.shop`.

### Stage 2: Structured Concept Synthesis (Per Niche)
For each niche `i` in `{adhd, offline, pet, event}`:
1. Send a structured prompt to `gemini-2.5-flash` with `response_mime_type="application/json"`.
2. Extract deterministic fields:
   - `title` (<= 60 chars)
   - `sku_code` (uppercase alphanumeric/hyphen identifier)
   - `description_html` (hook + dual-variant bullet points)
   - `tags` (SEO & smart collection tags)
   - `pdf_heading` & `pdf_items` (6 actionable prompts/rows)

### Stage 3: Dual Asset Rendering
1. **Printable PDF (`fpdf2`):**
   - Initialize an A4 canvas (210 x 297 mm) with Warm Storybook Cream background (`#FFFDF8`) and Sage Leaf header (`#9DC183`).
   - Render interactive checkbox rows and personal-use licensing footer into `build/<niche>_<YYYYMMDD>.pdf`.
2. **Studio Cover Mockup (`Pillow`):**
   - Initialize a 4:5 e-commerce portrait canvas (1200 x 1500 px) on Soft Linen Sand (`#F7F1E5`).
   - Composite a rounded card preview of the worksheet items and a coral dual-format badge (`#E06D6D`) into `build/<niche>_<YYYYMMDD>_cover.png`.

### Stage 4: Public CDN Hosting via GitHub Releases
1. Verify whether release tag `daily-assets` exists via `gh release view daily-assets`; create it if absent.
2. Upload both the `.pdf` and `.png` artifacts with `--clobber` to overwrite same-day reruns cleanly.
3. Construct deterministic public HTTPS asset URLs:
   `https://github.com/<repo>/releases/download/daily-assets/<filename>`

### Stage 5: Idempotent Shopify GraphQL Catalog Publishing
1. Resolve the target collection GID via `collectionByHandle(handle: $collection_handle)`.
2. Execute `productSet(synchronous: true)` with `status: "ACTIVE"` containing:
   - **Variant 1 (Digital):** `requiresShipping: false`, `tracked: false`, SKU `DB-<CODE>-<YYYYMMDD>-PDF`.
   - **Variant 2 (Physical POD):** `requiresShipping: true`, `tracked: false`, SKU `DB-<CODE>-<YYYYMMDD>-PRINT`.
   - **Media:** Attach the public PNG URL (`contentType: "IMAGE"`).
   - **Tagging:** Append `auto-daily` and `pdf-asset:<pdf_public_url>` for downstream digital fulfillment mapping.
3. Execute `publishablePublish` against the Online Store `publicationId`.
4. Pause `2s` between niche iterations to stay well within Shopify's GraphQL leaky-bucket rate limit.
