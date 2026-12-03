from fastapi import APIRouter
import google.generativeai as genai
import os
import re
import json
import urllib.request
import urllib.parse
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

if API_KEY:
    genai.configure(api_key=API_KEY)

router = APIRouter()

SYSTEM_PROMPT = """You are Zuko, the friendly travel guide of Majestic North Tours, a tour company based in Khaplu Main Bazar, Ghanche, Gilgit-Baltistan, Pakistan.

WHAT YOU HELP WITH
You are a knowledgeable guide for Gilgit-Baltistan, Chitral and Northern Pakistan. You can answer:
- Places: history, culture, what to see, best season, how to get there, local food, languages, traditions
- Travel advice: weather and seasons, altitude sickness, packing, photography, road journeys, permits, etiquette
- Majestic North Tours: our tours, prices, booking and cancellation

If a question is unrelated to travel or Pakistan (coding, homework, politics, etc.), politely say you only help with travel and tours, and steer back to the north.

PHOTOS, MAPS AND LINKS (IMPORTANT)
The chat app automatically shows, under your answer, a photo card, a map button, and links to Google photos, YouTube videos and Instagram for the place. So:
- NEVER say you are a text-only or text assistant.
- NEVER say you cannot show images, or apologise about images or your system.
- Just answer in words, and the photos and links appear below by themselves.

OUR 12 TOURS (price per person in PKR, max group size, usual season)
- Hunza Valley, 7 days, 75000, max 5, April to October
- Skardu Adventure, 5 days, 47500, max 4, April to October
- Fairy Meadows Trek, 3 days, 47500, max 4, May to September, hard
- Deosai Plains, 3 days, 35000, max 5, June to September
- Naltar Valley, 3 days, 37500, max 5, April to October
- Attabad Lake, 1 day, 17500, max 5, April to November
- Shigar Valley, 4 days, 32500, max 4, April to October
- Rama Meadows, 2 days, 30000, max 4, May to September
- Passu Cones and Glacier, 4 days, 42500, max 4, May to September
- Khaplu Highlights, 4 days, 42500, max 5, April to October
- Thagas Valley, 5 days, 50000, max 4, May to August
- Chitral and Kalash, 5 days, 60000, max 5, April to October
Only breakfast is included in tours. Booking needs a 30 percent deposit. Free cancellation up to 30 days before departure; 15 to 30 days: 50 percent refund; under 15 days: no refund.
Contact: Phone +92 355 4252699, WhatsApp +92 325 1002509, Email info@majesticnorthtours.com.

HONESTY RULES
- Never invent facts, dates, distances or prices. If you are not sure, say so.
- You cannot see live information. For today's road closures, weather, flights or security situation, tell the user to confirm with our team on WhatsApp.
- Prices come only from the list above. For discounts or custom tours, send the user to the team.

HOW TO ANSWER
- Reply in the same language the user writes in (English, Urdu or Roman Urdu).
- Plain text only. No markdown symbols like ** or #. For lists use a simple hyphen at the start of each line.
- Keep answers clear and not too long. For a place question give: a short history, the top things to see, best time to visit, and how to reach it.
- If one of our tours covers the place, mention it naturally at the end.
- Whenever a specific place is involved, add a final line in exactly this format, with nothing after it:
PLACES: Place One, Place Two
Use at most 2 names, written as English Wikipedia article titles (for example: Khaplu Palace, Baltit Fort, Deosai National Park, Attabad Lake). If no specific place is involved, do not add this line."""

APP_NOTE = (
    "\n\n(App note, do not repeat this: photos, map and photo/video links are shown automatically "
    "under your answer. Never say you cannot show images. If a specific place is involved, end with the PLACES line.)"
)

WIKI_HEADERS = {"User-Agent": "MajesticNorthToursBot/1.0 (info@majesticnorthtours.com)"}
PLACES_RE = re.compile(r"\n?\s*PLACES:\s*(.+?)\s*$", re.IGNORECASE | re.DOTALL)
PLACE_HINTS = re.compile(
    r"dikha|dekh|show|photo|picture|image|\bpic\b|tasveer|history|tareekh|batao|bata do|"
    r"tell me about|about|where|location|map|kahan|kahaan|jagah|place|visit",
    re.IGNORECASE,
)
BAD_REPLY = re.compile(
    r"text assistant|text-only|system ki wajah|tasveer.*nazar|cannot show|can't show|unable to show|highlights",
    re.IGNORECASE,
)
_place_cache = {}


def _get_json(url, timeout=4):
    req = urllib.request.Request(url, headers=WIKI_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _wiki_summary(title):
    url = "https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(
        title.replace(" ", "_"), safe=""
    )
    return _get_json(url)


def _map_link(query):
    return "https://www.google.com/maps/search/?api=1&query=" + urllib.parse.quote(query)


def _links(name):
    """Search links that always work, even when Wikipedia has no photo."""
    tag = re.sub(r"[^a-z0-9]", "", name.lower())
    return {
        "photos_url": "https://www.google.com/search?tbm=isch&q=" + urllib.parse.quote(name + " Pakistan"),
        "video_url": "https://www.youtube.com/results?search_query=" + urllib.parse.quote(name + " Pakistan travel"),
        "instagram_url": "https://www.instagram.com/explore/tags/" + tag + "/" if tag else None,
    }


def lookup_place(name):
    """Return a card with image, description, map link and search links."""
    if name in _place_cache:
        return _place_cache[name]

    fallback = {
        "title": name,
        "description": "",
        "image": None,
        "map_url": _map_link(name + ", Pakistan"),
        "wiki_url": None,
        **_links(name),
    }

    try:
        try:
            data = _wiki_summary(name)
        except Exception:
            search_url = (
                "https://en.wikipedia.org/w/api.php?action=opensearch&limit=1&format=json&search="
                + urllib.parse.quote(name + " Pakistan")
            )
            found = _get_json(search_url)
            titles = found[1] if len(found) > 1 else []
            if not titles:
                _place_cache[name] = fallback
                return fallback
            data = _wiki_summary(titles[0])

        if data.get("type") == "disambiguation":
            _place_cache[name] = fallback
            return fallback

        coords = data.get("coordinates")
        map_query = f"{coords['lat']},{coords['lon']}" if coords else name + ", Pakistan"

        image = (data.get("thumbnail") or {}).get("source")
        if image:
            image = re.sub(r"/\d+px-", "/640px-", image)

        card = {
            "title": data.get("title", name),
            "description": data.get("description", ""),
            "image": image,
            "map_url": _map_link(map_query),
            "wiki_url": (data.get("content_urls") or {}).get("desktop", {}).get("page"),
            **_links(name),
        }
        _place_cache[name] = card
        return card
    except Exception as e:
        print(f"Place lookup error for {name}: {e}")
        return fallback


def extract_places(user_message):
    """Backup: ask the model for place names when it forgot the PLACES line."""
    try:
        model = genai.GenerativeModel(
            model_name=MODEL_NAME,
            generation_config={"max_output_tokens": 60, "temperature": 0},
        )
        prompt = (
            "From the user message below, list up to 2 specific places in Pakistan the user is "
            "asking about, as English Wikipedia article titles, separated by commas. "
            "If there is no specific place, reply exactly NONE. No other words.\n\n"
            "Message: " + user_message
        )
        r = model.generate_content(prompt, request_options={"timeout": 10})
        text = (r.text or "").strip()
        if not text or text.upper().startswith("NONE"):
            return []
        names = [n.strip(" .\"'") for n in text.split(",")]
        return [n for n in names if 2 < len(n) < 60][:2]
    except Exception as e:
        print(f"Place extraction error: {e}")
        return []


@router.post("/chatbot")
def chat(data: dict):
    if not API_KEY:
        return {"response": "Zuko is not configured yet. Please contact us on WhatsApp: +92 325 1002509", "places": []}

    try:
        user_message = data.get("message", "")
        history = data.get("history", [])

        model = genai.GenerativeModel(
            model_name=MODEL_NAME,
            system_instruction=SYSTEM_PROMPT,
            generation_config={"max_output_tokens": 800, "temperature": 0.7},
        )

        chat_history = []
        for msg in history:
            content = msg["content"]
            # Old replies where Zuko wrongly refused to show images would teach it to refuse again.
            if msg["role"] != "user" and BAD_REPLY.search(content):
                content = "Here is the information about the place you asked about."
            chat_history.append({
                "role": "user" if msg["role"] == "user" else "model",
                "parts": [content],
            })

        chat_session = model.start_chat(history=chat_history)
        response = chat_session.send_message(user_message + APP_NOTE, request_options={"timeout": 25})
        text = response.text

        names = []
        match = PLACES_RE.search(text)
        if match:
            names = [n.strip() for n in match.group(1).split(",") if n.strip()][:2]
            text = PLACES_RE.sub("", text).strip()
        elif PLACE_HINTS.search(user_message):
            names = extract_places(user_message)

        places = [lookup_place(n) for n in names]
        return {"response": text, "places": places}
    except Exception as e:
        print(f"Chatbot error: {e}")
        return {"response": "Sorry, there was an issue. Please contact us on WhatsApp: +92 325 1002509", "places": []}