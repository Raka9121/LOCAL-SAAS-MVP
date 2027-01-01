import os
from dotenv import load_dotenv
from google import genai
from pydantic import BaseModel

load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

# 1. Define the exact data structure our SaaS wants
class OrderItem(BaseModel):
    item_name: str
    quantity: int
    unit: str

class CustomerRequest(BaseModel):
    customer_name: str
    items: list[OrderItem]
    delivery_note: str

# 2. Simulate a messy WhatsApp message from a local customer
messy_message = """
Bhaiya this is Rajesh from Jajpur Road. Urgent requirement: 
send 15 bags ACC cement and 4 buckets Asian Paints white 20L tomorrow morning.
"""

# 3. Force Gemini to return ONLY our strict JSON schema
response = client.models.generate_content(
    model="gemini-3.5-flash-lite",
    contents=messy_message,
    config={
        "response_mime_type": "application/json",
        "response_schema": CustomerRequest,
        "system_instruction": "Extract customer order details accurately. Use 'Unknown' if name or note is missing."
    },
)

print(response.text)