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
SHOPIFY_STORE_DOMAIN = os.environ["SHOPIFY_STORE_DOMAIN"]  # e.g., your-store.myshopify.com
GITHUB_REPOSITORY = os.environ["GITHUB_REPOSITORY"]        # e.g., prasathserv06-bot/generate_and_publish
RELEASE_TAG = "daily-assets"
API_VERSION = "2025-01"


def get_shopify_access_token() -> str:
    # 1. If a static shpat_ token is provided, use it directly
    static_token = os.environ.get("SHOPIFY_ADMIN_TOKEN", "").strip()
    if static_token:
        return static_token

    # 2. Otherwise, exchange Dev Dashboard Client ID & Client Secret for a fresh token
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

# Map your 4 Doodleberry niches to collection handles
NICHES = [
    {
        "key": "adhd",
        "collection_handle": "adhd-visual-productivity-systems",
        "niche_prompt": "ADHD & Visual Productivity Systems (e.g., dopamine menus, visual time-blocking sheets, low-energy reset checklists)",
        "pdf_price": "16.95",
        "print_price": "32.95",
        "print_label": "Printed 50-Sheet Spiral Desk Pad",
    },
    {
        "key": "offline",
        "collection_handle": "chronically-offline-analog-club",
        "niche_prompt": "Chronically Offline & Analog Hobby Club (e.g., silent book club logs, sourdough bake trackers, 35mm film shot journals)",
        "pdf_price": "11.95",
        "print_price": "48.95",
        "print_label": "Heavyweight Club Tee + Canvas Tote",
    },
    {
        "key": "pet",
        "collection_handle": "pet-parent-micro-identity-art",
        "niche_prompt": "Pet-Parent Micro-Identity & Art (e.g., breed-specific care trackers, emergency pet sitter cards, minimalist single-line dog/cat art)",
        "pdf_price": "14.95",
        "print_price": "54.95",
        "print_label": "Framed Matte Art Print (A3)",
    },
    {
        "key": "event",
        "collection_handle": "diy-milestone-event-suites",
        "niche_prompt": "DIY Milestone & Event Suites (e.g., minimalist wedding/baby shower table cards, welcome sign templates, milestone keepsakes)",
        "pdf_price": "29.95",
        "print_price": "44.95",
        "print_label": "Printed Hardcover Keepsake Guestbook",
    },
]

os.makedirs("build", exist_ok=True)


# ==========================================
# STEP 1: GENERATE TREND PRODUCT CONCEPT
# ==========================================
def generate_product_concept(niche: dict) -> dict:
    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = f"""
    You are an e-commerce product director for Doodleberry (doodleberry.shop), an Australian brand selling dual-format printable PDFs + physical POD products.
    Create ONE fresh, high-converting, trend-driven product for this niche: {niche['niche_prompt']}.
    Return ONLY valid JSON with these exact keys:
    {{
      "title": "Concise, appealing product title (max 60 chars)",
      "sku_code": "UPPERCASE-SHORT-CODE (max 12 chars, letters/hyphens only)",
      "description_html": "<p>2-sentence hook</p><ul><li><strong>Instant Printable PDF:</strong> ...</li><li><strong>{niche['print_label']}:</strong> ...</li></ul>",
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

    # Header band
    pdf.set_fill_color(157, 193, 131)  # #9DC183 Sage Leaf
    pdf.rect(15, 15, 180, 18, "F")
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(45, 49, 66)     # #2D3142 Deep Slate Charcoal
    pdf.set_xy(15, 19)
    pdf.cell(180, 10, concept["pdf_heading"][:55], align="C")

    # Checklist / Printable rows
    pdf.set_font("Helvetica", "", 12)
    y = 48
    for item in concept["pdf_items"]:
        pdf.set_draw_color(230, 222, 200)
        pdf.rect(20, y, 6, 6)
        pdf.set_xy(32, y - 1)
        pdf.multi_cell(155, 8, item)
        y += 18

    # Footer
    pdf.set_xy(15, 275)
    pdf.set_font("Helvetica", "I", 9)
    pdf.cell(180, 8, "Doodleberry | doodleberry.shop - For Personal Use Only", align="C")
    pdf.output(filepath)
    return filepath


def build_cover_mockup(concept: dict, niche: dict, filename: str) -> str:
    filepath = os.path.join("build", filename)
    # 4:5 e-commerce portrait ratio (1200 x 1500)
    img = Image.new("RGB", (1200, 1500), color=(247, 241, 229))  # #F7F1E5 Soft Linen Sand
    draw = ImageDraw.Draw(img)

    # Central printable/art card frame
    draw.rounded_rectangle([140, 160, 1060, 1220], radius=32, fill=(255, 253, 248), outline=(230, 222, 200), width=4)
    # Pastel sage accent header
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

    # Bottom dual-format badge
    draw.rounded_rectangle([220, 1280, 980, 1390], radius=45, fill=(224, 109, 109))
    draw.text(
        (285, 1318),
        f"INSTANT PDF (A4 + US LETTER)  |  {niche['print_label'].upper()[:26]}",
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
def shopify_graphql(query: str, variables: dict = None) -> dict:
    resp = requests.post(GRAPHQL_URL, headers=HEADERS, json={"query": query, "variables": variables or {}}, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    if "errors" in data:
        raise RuntimeError(f"Shopify GraphQL error: {data['errors']}")
    return data["data"]


def get_collection_id_by_handle(handle: str) -> str | None:
    query = """
    query($handle: String!) {
      collectionByHandle(handle: $handle) { id }
    }
    """
    data = shopify_graphql(query, {"handle": handle})
    col = data.get("collectionByHandle")
    return col["id"] if col else None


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


def create_active_shopify_product(concept: dict, niche: dict, image_url: str, pdf_url: str, pub_id: str | None):
    collection_id = get_collection_id_by_handle(niche["collection_handle"])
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
        "productType": niche["collection_handle"].replace("-", " ").title(),
        "status": "ACTIVE",
        "tags": concept["tags"] + ["auto-daily", f"pdf-asset:{pdf_url}"],
        "productOptions": [
            {
                "name": "Format",
                "values": [
                    {"name": "Instant Printable PDF (A4 + US Letter)"},
                    {"name": niche["print_label"]},
                ],
            }
        ],
        "variants": [
            {
                "optionValues": [{"optionName": "Format", "name": "Instant Printable PDF (A4 + US Letter)"}],
                "price": niche["pdf_price"],
                "sku": f"{sku_base}-PDF",
                "inventoryItem": {"tracked": False, "requiresShipping": False},
            },
            {
                "optionValues": [{"optionName": "Format", "name": niche["print_label"]}],
                "price": niche["print_price"],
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
    print(f"Created ACTIVE product: {result['product']['title']} ({product_id})")

    # Publish to Online Store sales channel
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
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")

    for niche in NICHES:
        print(f"--- Processing niche: {niche['key']} ---")
        concept = generate_product_concept(niche)
        slug = f"{niche['key']}_{stamp}"

        pdf_path = build_pdf(concept, f"{slug}.pdf")
        img_path = build_cover_mockup(concept, niche, f"{slug}_cover.png")

        pdf_public_url = upload_to_github_release(pdf_path)
        img_public_url = upload_to_github_release(img_path)

        create_active_shopify_product(concept, niche, img_public_url, pdf_public_url, pub_id)
        time.sleep(2)


if __name__ == "__main__":
    main()
