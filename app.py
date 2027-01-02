import os
import json
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from google import genai
from pydantic import BaseModel
from supabase import create_client

load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

def get_db():
    sb = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))
    if "session" in st.session_state and st.session_state.session:
        sb.postgrest.auth(st.session_state.session.access_token)
    return sb

st.set_page_config(page_title="AI Smart Estimate SaaS", page_icon="🧾")

if "user" not in st.session_state:
    st.session_state.user = None
if "session" not in st.session_state:
    st.session_state.session = None

# --- AUTHENTICATION SCREEN ---
if st.session_state.user is None:
    st.title("🧾 AI Smart Estimate SaaS")
    st.caption("Log in or create a free shop account to manage your rate card & GST estimates.")

    tab_login, tab_signup = st.tabs(["🔑 Login", "🆕 Create Shop Account"])

    with tab_login:
        email = st.text_input("Email", key="login_email")
        password = st.text_input("Password", type="password", key="login_pass")
        if st.button("Login", type="primary"):
            try:
                sb = get_db()
                res = sb.auth.sign_in_with_password({"email": email, "password": password})
                st.session_state.user = res.user
                st.session_state.session = res.session
                st.rerun()
            except Exception as e:
                st.error(f"Login failed: {e}")

    with tab_signup:
        new_email = st.text_input("Shop Email", key="signup_email")
        new_password = st.text_input("Choose Password (min 6 chars)", type="password", key="signup_pass")
        if st.button("Create Account", type="primary"):
            try:
                sb = get_db()
                sb.auth.sign_up({"email": new_email, "password": new_password})
                st.success("Account created! Switch to the Login tab and sign in.")
            except Exception as e:
                st.error(f"Signup failed: {e}")

    st.stop()

# --- LOGGED-IN USER SESSION ---
db = get_db()
user_id = st.session_state.user.id

with st.sidebar:
    st.success(f"Logged in: {st.session_state.user.email}")
    if st.button("Logout"):
        db.auth.sign_out()
        st.session_state.user = None
        st.session_state.session = None
        st.rerun()

biz_res = db.table("businesses").select("*").eq("user_id", user_id).execute()

if not biz_res.data:
    st.title("🏪 Step 1: Set Up Your Shop Profile")
    with st.form("shop_setup_form"):
        shop_name = st.text_input("Shop / Business Name*", placeholder="e.g. Maa Tarini Hardware & Paints")
        phone = st.text_input("WhatsApp Phone Number", placeholder="e.g. 9876543210")
        gstin = st.text_input("GSTIN (Optional)", placeholder="e.g. 21AABCU9603R1ZM")
        if st.form_submit_button("Save Shop Profile", type="primary"):
            if not shop_name.strip():
                st.warning("Please enter your Shop Name.")
            else:
                db.table("businesses").insert({
                    "user_id": user_id,
                    "shop_name": shop_name.strip(),
                    "phone": phone.strip(),
                    "gstin": gstin.strip()
                }).execute()
                st.rerun()
    st.stop()

business = biz_res.data[0]
business_id = business["id"]

# Fetch this shop's live catalog from Supabase
items_res = db.table("catalog_rates").select("*").eq("business_id", business_id).order("created_at", desc=True).execute()
catalog_data = items_res.data or []

class MatchedItem(BaseModel):
    catalog_item: str
    quantity: int

class CustomerEstimate(BaseModel):
    customer_name: str
    items: list[MatchedItem]
    delivery_note: str

st.title(f"🧾 {business['shop_name']}")
st.caption(f"Phone: {business['phone'] or 'N/A'} | GSTIN: {business['gstin'] or 'Unregistered'}")

tab_est, tab_catalog = st.tabs(["⚡ Create GST Estimate", "📋 My Rate Card (Add Items)"])

# --- TAB 1: LIVE DATABASE AI ESTIMATOR ---
with tab_est:
    if not catalog_data:
        st.warning("Your Rate Card is empty! Switch to *📋 My Rate Card (Add Items)* and add your items first.")
    else:
        rate_lookup = {row["item_name"]: row for row in catalog_data}
        available_names = list(rate_lookup.keys())

        user_input = st.text_area(
            "Paste Customer Message (English, Hindi, or Odia):",
            placeholder="e.g. Mu Suresh kahuchi, 10 bag cement au 2 bucket Asian paints white rate kete haba?",
            height=110
        )

        if st.button("Generate & Save GST Estimate", type="primary"):
            if not user_input.strip():
                st.warning("Please paste a customer message first.")
            else:
                prompt = f"Shop Catalog: {available_names}\nCustomer Message: {user_input}"
                with st.spinner("Matching your shop's live prices & calculating GST..."):
                    response = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=prompt,
                        config={
                            "response_mime_type": "application/json",
                            "response_schema": CustomerEstimate,
                            "system_instruction": "Match requested items to the closest exact name in the provided Shop Catalog. Understand Odia, Hindi, and English. If an item is not in the catalog, set catalog_item to 'Not in Catalog'."
                        },
                    )
                    data = json.loads(response.text)

                st.subheader(f"Estimate for: {data['customer_name']}")
                st.caption(f"Note: {data['delivery_note']}")

                rows = []
                grand_subtotal = 0.0
                grand_gst = 0.0

                for item in data["items"]:
                    name = item["catalog_item"]
                    qty = item["quantity"]
                    if name in rate_lookup:
                        info = rate_lookup[name]
                        rate = float(info["price"])
                        gst_pct = int(info["gst_percent"])
                        unit = info["unit"]
                    else:
                        rate, gst_pct, unit = 0.0, 0, "-"

                    subtotal = rate * qty
                    gst_amt = subtotal * (gst_pct / 100)
                    total = subtotal + gst_amt

                    grand_subtotal += subtotal
                    grand_gst += gst_amt

                    rows.append({
                        "Item": name,
                        "Unit": unit,
                        "Qty": qty,
                        "Rate (₹)": rate,
                        "GST %": f"{gst_pct}%",
                        "Total (₹)": round(total, 2)
                    })

                if rows:
                    st.table(pd.DataFrame(rows))
                    grand_total = round(grand_subtotal + grand_gst, 2)
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Subtotal", f"₹{grand_subtotal:,.2f}")
                    c2.metric("Total GST", f"₹{grand_gst:,.2f}")
                    c3.metric("Grand Total", f"₹{grand_total:,.2f}")

                    # Save this estimate to Supabase 'transactions' table
                    db.table("transactions").insert({
                        "business_id": business_id,
                        "customer_name": data["customer_name"],
                        "raw_message": user_input,
                        "items_json": rows,
                        "subtotal": round(grand_subtotal, 2),
                        "gst_total": round(grand_gst, 2),
                        "grand_total": grand_total
                    }).execute()
                    st.success("✅ Estimate saved to your shop history!")

# --- TAB 2: CUSTOM RATE CARD MANAGER ---
with tab_catalog:
    st.subheader("Add New Item to Your Price List")
    with st.form("add_item_form", clear_on_submit=True):
        c1, c2 = st.columns([2, 1])
        item_name = c1.text_input("Item Name & Size*", placeholder="e.g. ACC Cement (50kg Bag)")
        unit = c2.selectbox("Unit", ["Bag", "Piece", "Bucket", "Box", "Kg", "Length", "Sq.Ft", "Service"])

        c3, c4 = st.columns(2)
        price = c3.number_input("Selling Rate (₹)*", min_value=0.0, step=10.0)
        gst_pct = c4.selectbox("GST %", [0, 5, 12, 18, 28], index=3)

        if st.form_submit_button("➕ Add Item to Rate Card", type="primary"):
            if not item_name.strip() or price <= 0:
                st.warning("Enter a valid item name and price greater than 0.")
            else:
                db.table("catalog_rates").insert({
                    "business_id": business_id,
                    "item_name": item_name.strip(),
                    "unit": unit,
                    "price": price,
                    "gst_percent": gst_pct
                }).execute()
                st.success(f"Added '{item_name}' to your rate card!")
                st.rerun()

    st.divider()
    st.subheader("Your Saved Items")
    if catalog_data:
        df_items = pd.DataFrame(catalog_data)[["item_name", "unit", "price", "gst_percent"]]
        df_items.columns = ["Item Name", "Unit", "Rate (₹)", "GST %"]
        st.table(df_items)
    else:
        st.info("Your rate card is empty. Add 3–4 items above!")