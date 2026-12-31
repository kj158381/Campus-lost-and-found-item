import json
import os
import urllib.error
import urllib.request


def _guided_answer(question):
    q = question.lower()
    if any(word in q for word in ("report", "post", "upload", "lost", "found")):
        return "To create a report, open Report an Item, choose Lost or Found, add a clear title, category, campus area, date and (if possible) a photo, then submit. The matching engine will check for similar reports."
    if any(word in q for word in ("claim", "owner", "prove", "proof")):
        return "Open the found-item listing and submit a claim with identifying details only the real owner would know. The finder reviews the proof. If approved, you receive a QR pass for collection."
    if any(word in q for word in ("qr", "pickup", "pick up", "handover", "hand over")):
        return "After a claim is approved, open your claim pass and show its QR code to the item owner or campus security desk. They verify the pass and confirm the physical handover."
    if any(word in q for word in ("message", "chat", "contact")):
        return "Open an item listing and choose Message to start a private conversation with its reporter. Keep sensitive personal information out of public listing descriptions."
    if any(word in q for word in ("verify", "student", "college email")):
        return "Open Verification in the sidebar, submit your college email and department, then wait for a campus administrator to review your request. Do not upload passwords or sensitive identity documents."
    if any(word in q for word in ("save", "bookmark", "watchlist")):
        return "Open an item and choose Save this item. You can find it later from Saved Items in the sidebar."
    return "I can help with reporting lost or found items, matching, ownership claims, QR handover, messaging, saved items and student verification. Tell me which step you are trying to complete."


def answer_question(question):
    """Use Gemini when configured; otherwise return safe built-in campus guidance."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return _guided_answer(question), "guided"
    prompt = (
        "You are the Campus Lost & Found help assistant. Answer only questions about using "
        "a campus lost-and-found platform. Be concise, safe and practical. Never request "
        "passwords, OTPs, payment details or sensitive identity documents. Do not claim to "
        "have checked private account data. User question: " + question
    )
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.25, "maxOutputTokens": 280},
    }
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key=" + api_key
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            data = json.loads(response.read().decode("utf-8"))
        answer = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        return answer[:1800], "gemini"
    except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError, json.JSONDecodeError):
        return _guided_answer(question), "guided"
