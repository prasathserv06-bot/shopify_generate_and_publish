# Doodleberry Daily Product Pipeline (`doodleberry.shop`)

Automated daily content, asset, and catalog pipeline for **Doodleberry** (`doodleberry.shop`), built with **Python**, **Google Gemini API**, **GitHub Actions**, and the **Shopify Admin GraphQL API**.

Every day at **9:00 AM Melbourne time (AEDT/AEST)**, this pipeline automatically researches trend-aligned product concepts across four core niches, generates print-ready A4 PDFs and 4:5 studio cover mockups, hosts them on a public GitHub Release CDN, and publishes dual-variant (`Instant Printable PDF` + `Physical POD`) active products directly to Shopify.

---

## Core Niches & Collections
1. **ADHD & Visual Productivity Systems** (`adhd-visual-productivity-systems`) — Visual time-blocking sheets, dopamine menus, and low-energy reset checklists.
2. **Chronically Offline & Analog Club** (`chronically-offline-analog-club`) — Silent book club logs, sourdough hydration trackers, and 35mm film shot journals.
3. **Pet-Parent Micro-Identity & Art** (`pet-parent-micro-identity-art`) — Breed care trackers, emergency pet sitter cards, and minimalist single-line art prints.
4. **DIY Milestone & Event Suites** (`diy-milestone-event-suites`) — Minimalist wedding/baby shower table cards, welcome signs, and keepsake guestbooks.

---

## Setup & Configuration

### 1. Shopify Custom App Scopes
In the Shopify Dev Dashboard, ensure your app has the following Admin API access scopes enabled and released:
- `write_products`
- `read_products`
- `write_files`
- `read_publications`
- `write_publications`

### 2. GitHub Repository Secrets
Navigate to **Settings -> Secrets and variables -> Actions** and add:
- `GEMINI_API_KEY`: Your Google AI Studio API key.
- `SHOPIFY_STORE_DOMAIN`: Your store's `.myshopify.com` domain.
- `SHOPIFY_ADMIN_TOKEN`: Your `shpat_...` Admin API token *(or `SHOPIFY_CLIENT_ID` and `SHOPIFY_CLIENT_SECRET` if using OAuth client credentials)*.

### 3. Workflow Permissions
Navigate to **Settings -> Actions -> General -> Workflow permissions**, select **Read and write permissions**, and save so the pipeline can upload generated `.pdf` and `.png` files to GitHub Releases.

---

## Running Manually
1. Open the **Actions** tab in GitHub.
2. Select **Doodleberry Daily Product Pipeline**.
3. Click **Run workflow** to trigger an immediate run outside the daily 9:00 AM schedule.
