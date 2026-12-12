import os
import json
import time
import subprocess
import requests
from datetime import datetime, timezone
from fpdf import FPDF
from PIL import Image, ImageDraw, ImageFont
from google import genai
from google.genai import types

# ==========================================
# CONFIGURATION & CREDENTIALS
# ==========================================
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
SHOPIFY_STORE_DOMAIN = os.environ["SHOPIFY_STORE_DOMAIN"]
GITHUB_REPOSITORY = os.environ["GITHUB_REPOSITORY"]
RELEASE_TAG = "daily-assets"
API_VERSION = "2025-01"


def get_shopify_access_token() -> str:
    static_token = os.environ.get("SHOPIFY_ADMIN_TOKEN", "").strip()
    if static_token:
        return static_token

    client_id = os.environ["SHOPIFY_CLIENT_ID"].strip()
    client_secret = os.environ["SHOPIFY_CLIENT_SECRET"].strip()
    token_url = f"https://{SHOPIFY_STORE_DOMAIN}/admin/oauth/access_token"
    resp = requests.post(
        token_url,
        json={
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "client_credentials",
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


SHOPIFY_ACCESS_TOKEN = get_shopify_access_token()
GRAPHQL_URL = f"https://{SHOPIFY_STORE_DOMAIN}/admin/api/{API_VERSION}/graphql.json"
HEADERS = {
    "Content-Type": "application/json",
    "X-Shopify-Access-Token": SHOPIFY_ACCESS_TOKEN,
}

# ==========================================
# TOP 3 HIGH-CONVERTING DOODLEBERRY CATEGORIES
# ==========================================
# Optimized for a 3-category Shopify store structure:
# 1. Mindful Productivity & Analog Club (High repeat digital + desk pad buyers)
# 2. Modern Pet-Parent Art & Care (High AOV custom/breed wall art + sitter cards)
# 3. Milestone & Event Keepsake Suites (High-ticket wedding/baby shower bundles)

TOP_3_CATEGORIES = [
    {
        "key": "productivity_analog",
        "slot_index": 0,
        "collection_title": "Mindful Productivity & Analog Club",
        "preferred_handles": [
            "mindful-productivity-analog-club",
            "adhd-visual-productivity-systems",
            "chronically-offline-analog-club",
        ],
        "niche_prompt": (
            "Mindful Productivity & Analog Club: ADHD visual time-blocking sheets, "
            "dopamine menus, low-energy reset checklists, silent book club reading logs, "
            "and analog hobby trackers in a warm cream and pastel sage aesthetic"
        ),
        "pdf_price": "16.95",
        "print_price": "34.95",
        "print_label": "Printed 50-Sheet Spiral Desk Pad",
    },
    {
        "key": "pet_parent",
        "slot_index": 1,
        "collection_title": "Modern Pet-Parent Art & Care",
        "preferred_handles": [
            "modern-pet-parent-art-care",
            "pet-parent-micro-identity-art",
        ],
        "niche_prompt": (
            "Modern Pet-Parent Art & Care: minimalist single-line dog or cat wall art, "
            "breed-specific daily care checklists, and emergency pet-sitter info cards"
        ),
        "pdf_price": "14.95",
        "print_price": "54.95",
        "print_label": "Framed Matte Art Print (A3)",
    },
    {
        "key": "milestone_events",
        "slot_index": 2,
        "collection_title": "Milestone & Event Keepsake Suites",
        "preferred_handles": [
            "milestone-event-keepsake-suites",
            "diy-milestone-event-suites",
        ],
        "niche_prompt": (
            "Milestone & Event Keepsake Suites: minimalist wedding & baby shower "
            "arched welcome signs, table number cards, menus, and keepsake guestbook prompts"
        ),
        "pdf_price": "29.95",
        "print_price": "44.95",
        "print_label": "Printed Linen Hardcover Guestbook",
    },
]

os.makedirs("build", exist_ok=True)


# ==========================================
# SHOPIFY GRAPHQL HELPERS
# ==========================================
def shopify_graphql(query: str, variables: dict = None) -> dict:
    resp = requests.post(
        GRAPHQL_URL,
        headers=HEADERS,
        json={"query": query, "variables": variables or {}},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    if "errors" in data:
        raise RuntimeError(f"Shopify GraphQL error: {data['errors']}")
    return data["data"]


def fetch_store_collections() -> list[dict]:
    query = """
    query {
      collections(first: 10, sortKey: UPDATED_AT, reverse: true) {
        nodes {
          id
          title
          handle
        }
      }
    }
    """
    data = shopify_graphql(query)
    nodes = data["collections"]["nodes"]
    custom = [c for c in nodes if c["handle"] != "frontpage"]
    return (custom if len(custom) >= 3 else nodes)[:3]


def get_online_store_publication_id() -> str | None:
    query = """
    query {
      publications(first: 10) {
        nodes { id name }
      }
    }
    """
    data = shopify_graphql(query)
    for pub in data["publications"]["nodes"]:
        if "Online Store" in pub["name"]:
            return pub["id"]
    return None


def resolve_target_collection(category: dict, store_collections: list[dict]) -> tuple[str | None, str]:
    for col in store_collections:
        if col["handle"] in category["preferred_handles"]:
            return col["id"], col["title"]
    if store_collections:
        idx = category["slot_index"] % len(store_collections)
        return store_collections[idx]["id"], store_collections[idx]["title"]
    return None, category["collection_title"]


# ==========================================
# STEP 1: GENERATE TREND PRODUCT CONCEPT
# ==========================================
def generate_product_concept(category: dict) -> dict:
    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = f"""
    You are an e-commerce product director for Doodleberry (doodleberry.shop), an Australian brand selling dual-format printable PDFs + physical POD products.
    Create ONE fresh, high-converting, trend-driven product for this category: {category['niche_prompt']}.
    Return ONLY valid JSON with these exact keys:
    {{
      "title": "Concise, appealing product title (max 60 chars)",
      "sku_code": "UPPERCASE-SHORT-CODE (max 12 chars, letters/hyphens only)",
      "description_html": "<p>2-sentence hook</p><ul><li><strong>Instant Printable PDF:</strong> ...</li><li><strong>{category['print_label']}:</strong> ...</li></ul>",
      "tags": ["tag1", "tag2", "tag3"],
      "pdf_heading": "Title printed at the top of the PDF worksheet/print",
      "pdf_items": ["Checklist or prompt line 1", "Line 2", "Line 3", "Line 4", "Line 5", "Line 6"]
    }}
    """
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    return json.loads(response.text)


# ==========================================
# STEP 2: GENERATE PRINTABLE PDF & MOCKUP PNG
# ==========================================
def build_pdf(concept: dict, filename: str) -> str:
    filepath = os.path.join("build", filename)
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.add_page()
    pdf.set_fill_color(255, 253, 248)  # #FFFDF8 Warm Storybook Cream
    pdf.rect(0, 0, 210, 297, "F")

    pdf.set_fill_color(157, 193, 131)  # #9DC183 Sage Leaf
    pdf.rect(15, 15, 180, 18, "F")
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(45, 49, 66)     # #2D3142 Deep Slate Charcoal
    pdf.set_xy(15, 19)
    pdf.cell(180, 10, concept["pdf_heading"][:55], align="C")

    pdf.set_font("Helvetica", "", 12)
    y = 48
    for item in concept["pdf_items"]:
        pdf.set_draw_color(230, 222, 200)
        pdf.rect(20, y, 6, 6)
        pdf.set_xy(32, y - 1)
        pdf.multi_cell(155, 8, item)
        y += 18

    pdf.set_xy(15, 275)
    pdf.set_font("Helvetica", "I", 9)
    pdf.cell(180, 8, "Doodleberry | doodleberry.shop - For Personal Use Only", align="C")
    pdf.output(filepath)
    return filepath


def build_cover_mockup(concept: dict, category: dict, filename: str) -> str:
    filepath = os.path.join("build", filename)
    img = Image.new("RGB", (1200, 1500), color=(247, 241, 229))  # #F7F1E5 Soft Linen Sand
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle([140, 160, 1060, 1220], radius=32, fill=(255, 253, 248), outline=(230, 222, 200), width=4)
    draw.rounded_rectangle([200, 220, 1000, 340], radius=16, fill=(157, 193, 131))

    font_lg = ImageFont.load_default(size=42)
    font_md = ImageFont.load_default(size=28)
    font_sm = ImageFont.load_default(size=22)

    draw.text((230, 255), concept["pdf_heading"][:36], fill=(45, 49, 66), font=font_lg)

    y = 400
    for line in concept["pdf_items"][:5]:
        draw.rounded_rectangle([210, y, 245, y + 35], radius=6, outline=(224, 109, 109), width=4)
        draw.text((270, y + 2), line[:44], fill=(45, 49, 66), font=font_md)
        y += 110

    draw.rounded_rectangle([220, 1280, 980, 1390], radius=45, fill=(224, 109, 109))
    draw.text(
        (285, 1318),
        f"INSTANT PDF (A4 + US LETTER)  |  {category['print_label'].upper()[:26]}",
        fill=(255, 255, 255),
        font=font_sm,
    )

    img.save(filepath, "PNG", optimize=True)
    return filepath


# ==========================================
# STEP 3: UPLOAD TO GITHUB RELEASE (PUBLIC CDN)
# ==========================================
def upload_to_github_release(filepath: str) -> str:
    create_check = subprocess.run(["gh", "release", "view", RELEASE_TAG], capture_output=True)
    if create_check.returncode != 0:
        subprocess.run(
            ["gh", "release", "create", RELEASE_TAG, "--title", "Doodleberry Daily Assets", "--notes", "Automated product media & PDFs"],
            check=True,
        )

    subprocess.run(["gh", "release", "upload", RELEASE_TAG, filepath, "--clobber"], check=True)
    basename = os.path.basename(filepath)
    return f"https://github.com/{GITHUB_REPOSITORY}/releases/download/{RELEASE_TAG}/{basename}"


# ==========================================
# STEP 4: PUSH ACTIVE PRODUCT TO SHOPIFY
# ==========================================
def create_active_shopify_product(
    concept: dict,
    category: dict,
    image_url: str,
    pdf_url: str,
    pub_id: str | None,
    store_collections: list[dict],
):
    collection_id, collection_title = resolve_target_collection(category, store_collections)
    date_slug = datetime.now(timezone.utc).strftime("%Y%m%d")
    sku_base = f"DB-{concept['sku_code']}-{date_slug}"

    full_html = (
        f"{concept['description_html']}"
        f"<p><em>Digital file reference: {os.path.basename(pdf_url)} (A4 &amp; US Letter 300 DPI)</em></p>"
    )

    mutation = """
    mutation productSet($input: ProductSetInput!) {
      productSet(synchronous: true, input: $input) {
        product {
          id
          title
          handle
        }
        userErrors {
          field
          message
        }
      }
    }
    """

    product_input = {
        "title": concept["title"],
        "descriptionHtml": full_html,
        "vendor": "Doodleberry",
        "productType": collection_title,
        "status": "ACTIVE",
        "tags": concept["tags"] + ["auto-daily", f"pdf-asset:{pdf_url}"],
        "productOptions": [
            {
                "name": "Format",
                "values": [
                    {"name": "Instant Printable PDF (A4 + US Letter)"},
                    {"name": category["print_label"]},
                ],
            }
        ],
        "variants": [
            {
                "optionValues": [{"optionName": "Format", "name": "Instant Printable PDF (A4 + US Letter)"}],
                "price": category["pdf_price"],
                "sku": f"{sku_base}-PDF",
                "inventoryItem": {"tracked": False, "requiresShipping": False},
            },
            {
                "optionValues": [{"optionName": "Format", "name": category["print_label"]}],
                "price": category["print_price"],
                "sku": f"{sku_base}-PRINT",
                "inventoryItem": {"tracked": False, "requiresShipping": True},
            },
        ],
        "files": [
            {
                "originalSource": image_url,
                "contentType": "IMAGE",
                "alt": concept["title"],
            }
        ],
    }

    if collection_id:
        product_input["collections"] = [collection_id]

    result = shopify_graphql(mutation, {"input": product_input})["productSet"]
    if result["userErrors"]:
        raise RuntimeError(f"Product creation errors: {result['userErrors']}")

    product_id = result["product"]["id"]
    print(f"Created ACTIVE product: {result['product']['title']} -> Collection: {collection_title} ({product_id})")

    if pub_id:
        pub_mutation = """
        mutation publishablePublish($id: ID!, $input: [PublicationInput!]!) {
          publishablePublish(id: $id, input: $input) {
            userErrors { field message }
          }
        }
        """
        shopify_graphql(pub_mutation, {"id": product_id, "input": [{"publicationId": pub_id}]})


def main():
    pub_id = get_online_store_publication_id()
    store_collections = fetch_store_collections()
    print("Resolved 3 store collections:", [(c["title"], c["handle"]) for c in store_collections])

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")

    for category in TOP_3_CATEGORIES:
        print(f"--- Processing category: {category['key']} ---")
        concept = generate_product_concept(category)
        slug = f"{category['key']}_{stamp}"

        pdf_path = build_pdf(concept, f"{slug}.pdf")
        img_path = build_cover_mockup(concept, category, f"{slug}_cover.png")

        pdf_public_url = upload_to_github_release(pdf_path)
        img_public_url = upload_to_github_release(img_path)

        create_active_shopify_product(concept, category, img_public_url, pdf_public_url, pub_id, store_collections)
        time.sleep(2)


if __name__ == "__main__":
    main()
