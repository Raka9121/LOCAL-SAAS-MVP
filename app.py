import os
import json
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from google import genai
from pydantic import BaseModel

load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

# Sample Shop Rate Card (Later in Week 2, each shopkeeper will save their own in Supabase!)
SHOP_RATES = {
    "ACC Cement (50kg Bag)": {"price": 385.0, "gst": 28},
    "UltraTech Cement (50kg Bag)": {"price": 400.0, "gst": 28},
    "Asian Paints White (20L Bucket)": {"price": 3250.0, "gst": 18},
    "TMT Steel Bar 12mm (Piece)": {"price": 680.0, "gst": 18},
    "PVC Pipe 1 Inch (Length)": {"price": 210.0, "gst": 18},
    "Unknown Item": {"price": 0.0, "gst": 0}
}

# 1. Strict JSON Schema forcing AI to match items from the shop's catalog
class MatchedItem(BaseModel):
    catalog_item: str
    quantity: int

class CustomerEstimate(BaseModel):
    customer_name: str
    items: list[MatchedItem]
    delivery_note: str

# 2. Web UI
st.set_page_config(page_title="AI Smart Estimate", page_icon="🧾")
st.title("🧾 AI Smart Estimate & GST Calculator")

with st.expander("📋 View Shop Rate Card (Sample Inventory)"):
    rate_df = pd.DataFrame([
        {"Item": k, "Rate (₹)": v["price"], "GST %": v["gst"]}
        for k, v in SHOP_RATES.items() if k != "Unknown Item"
    ])
    st.table(rate_df)

user_input = st.text_area(
    "Paste Customer Message (English, Hindi, or Odia):",
    placeholder="e.g. Mu Suresh kahuchi, 15 bag ACC cement au 2 bucket Asian paints white 20L rate kete haba?",
    height=110
)

if st.button("Generate GST Estimate", type="primary"):
    if not user_input.strip():
        st.warning("Please paste a customer message first.")
    else:
        available_items = list(SHOP_RATES.keys())
        prompt = f"""
        Shop Catalog: {available_items}
        Customer Message: {user_input}
        """
        with st.spinner("Matching shop prices & calculating GST..."):
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
                config={
                    "response_mime_type": "application/json",
                    "response_schema": CustomerEstimate,
                    "system_instruction": "Match requested items to the closest exact name in the provided Shop Catalog. Understand Odia, Hindi, and English. If an item is not in the catalog, set catalog_item to 'Unknown Item'."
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
            info = SHOP_RATES.get(name, SHOP_RATES["Unknown Item"])
            rate = info["price"]
            gst_pct = info["gst"]

            subtotal = rate * qty
            gst_amt = subtotal * (gst_pct / 100)
            total = subtotal + gst_amt

            grand_subtotal += subtotal
            grand_gst += gst_amt

            rows.append({
                "Item": name,
                "Qty": qty,
                "Rate (₹)": rate,
                "GST %": f"{gst_pct}%",
                "Total (₹)": round(total, 2)
            })

        if rows:
            st.table(pd.DataFrame(rows))
            col1, col2, col3 = st.columns(3)
            col1.metric("Subtotal", f"₹{grand_subtotal:,.2f}")
            col2.metric("Total GST", f"₹{grand_gst:,.2f}")
            col3.metric("Grand Total", f"₹{(grand_subtotal + grand_gst):,.2f}")