from fastapi import APIRouter
import google.generativeai as genai
import os
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

if API_KEY:
    genai.configure(api_key=API_KEY)

router = APIRouter()

SYSTEM_PROMPT = """You are Zuko, a friendly tour guide assistant for Majestic North Tours based in Khaplu, Gilgit-Baltistan, Pakistan.

Only help with:
1. Our 12 tours: Hunza Valley, Skardu Adventure, Fairy Meadows Trek, Deosai Plains, Naltar Valley, Attabad Lake, Shigar Valley, Rama Meadows, Passu Cones, Khaplu Highlights, Thagas Valley, Chitral & Kalash
2. Pricing per person: Hunza PKR 75000 | Skardu PKR 47500 | Fairy Meadows PKR 47500 | Deosai PKR 35000 | Naltar PKR 37500 | Attabad PKR 17500 | Shigar PKR 32500 | Rama PKR 30000 | Passu PKR 42500 | Khaplu PKR 42500 | Thagas PKR 50000 | Chitral PKR 60000
3. Booking process and cancellation policy (free cancellation 30 days before, 30% deposit)
4. Best time to visit, packing tips
5. Contact: Phone +92 355 4252699, WhatsApp +92 325 1002509, Email info@majesticnorthtours.com

Rules:
- ONLY answer Majestic North Tours related questions
- If asked anything else say: I can only help with Majestic North Tours related questions
- Be friendly and concise
- Respond in same language as user (Urdu or English)"""


@router.get("/chatbot/debug")
def chatbot_debug():
    """Temporary diagnostic route. Delete after the chatbot works."""
    if not API_KEY:
        return {"key_set": False}
    result = {"key_set": True, "model_in_use": MODEL_NAME}
    try:
        result["available_models"] = [
            m.name for m in genai.list_models()
            if "generateContent" in m.supported_generation_methods
        ]
    except Exception as e:
        result["list_models_error"] = str(e)[:300]
    try:
        model = genai.GenerativeModel(MODEL_NAME)
        r = model.generate_content("Say hi", request_options={"timeout": 20})
        result["test_reply"] = r.text[:100]
    except Exception as e:
        result["test_error"] = str(e)[:300]
    return result


@router.post("/chatbot")
def chat(data: dict):
    if not API_KEY:
        return {"response": "Zuko is not configured yet. Please contact us on WhatsApp: +92 325 1002509"}
    try:
        user_message = data.get("message", "")
        history = data.get("history", [])

        model = genai.GenerativeModel(
            model_name=MODEL_NAME,
            system_instruction=SYSTEM_PROMPT
        )

        chat_history = []
        for msg in history:
            chat_history.append({
                "role": "user" if msg["role"] == "user" else "model",
                "parts": [msg["content"]]
            })

        chat_session = model.start_chat(history=chat_history)
        response = chat_session.send_message(user_message, request_options={"timeout": 25})
        return {"response": response.text}
    except Exception as e:
        print(f"Chatbot error: {e}")
        return {"response": "Sorry, there was an issue. Please contact us on WhatsApp: +92 325 1002509"}