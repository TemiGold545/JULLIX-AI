import os
from pathlib import Path
from flask import Flask, jsonify, request, send_from_directory
from dotenv import load_dotenv
from google import genai
from google.genai import types

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR.parent / "frontend"
load_dotenv(BASE_DIR / ".env")

app = Flask(__name__, static_folder=str(FRONTEND_DIR), static_url_path="")
API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

@app.get("/")
def home():
    return send_from_directory(FRONTEND_DIR, "index.html")

@app.get("/<path:path>")
def static_files(path):
    candidate = FRONTEND_DIR / path
    if candidate.is_file():
        return send_from_directory(FRONTEND_DIR, path)
    return jsonify({"error": "Not found"}), 404

@app.get("/api/health")
def health():
    return jsonify({"ok": True, "ai_configured": bool(API_KEY)})

@app.post("/api/chat")
def chat():
    if not API_KEY:
        return jsonify({"error": "Jullix is not connected to an AI provider yet. Add GEMINI_API_KEY to the backend environment settings."}), 503

    body = request.get_json(silent=True) or {}
    messages = body.get("messages", [])
    if not isinstance(messages, list) or not messages:
        return jsonify({"error": "Please send a message."}), 400

    contents = []
    for item in messages[-20:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        text = item.get("content", "")
        if role not in ("user", "assistant") or not isinstance(text, str):
            continue
        if not text.strip():
            continue
        contents.append(types.Content(
            role="user" if role == "user" else "model",
            parts=[types.Part.from_text(text=text[:12000])]
        ))

    if not contents or contents[-1].role != "user":
        return jsonify({"error": "Your latest message is missing."}), 400

    try:
        client = genai.Client(api_key=API_KEY)
        response = client.models.generate_content(
            model=MODEL,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=(
                    "You are Jullix, a friendly, thoughtful, and helpful AI assistant. "
                    "Explain clearly, be respectful, admit uncertainty, and use concise "
                    "steps when useful. Do not claim to have performed actions you cannot perform."
                ),
                temperature=0.7,
                max_output_tokens=1200
            )
        )
        reply = (response.text or "").strip()
        if not reply:
            return jsonify({"error": "The AI returned an empty response. Please try again."}), 502
        return jsonify({"reply": reply})
    except Exception:
        app.logger.exception("AI provider request failed")
        return jsonify({"error": "Jullix could not get a response from the AI provider. Check the API key, model setting, provider quota, and server logs."}), 502

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=False)
