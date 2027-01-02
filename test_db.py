import os
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()
url = os.getenv("SUPABASE_URL")
key = os.getenv("SUPABASE_KEY")
supabase = create_client(url, key)

# 1. Create a sample test shop in 'businesses'
shop = supabase.table("businesses").insert({
    "shop_name": "Jajpur Hardware & Paints",
    "phone": "9876543210",
    "gstin": "21AABCU9603R1ZM"
}).execute()

shop_id = shop.data[0]["id"]
print("Created Shop ID:", shop_id)

# 2. Add a sample item to 'catalog_rates' for this shop
item = supabase.table("catalog_rates").insert({
    "business_id": shop_id,
    "item_name": "ACC Cement (50kg Bag)",
    "unit": "Bag",
    "price": 385.00,
    "gst_percent": 28
}).execute()

print("Saved Item:", item.data[0])