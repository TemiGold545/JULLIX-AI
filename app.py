
import os
import re
import logging
from pathlib import Path

import requests
from ddgs import DDGS
from flask import Flask, request, jsonify, send_from_directory

# JULLIX CONFIGURATION
BASE_DIR = Path(__file__).resolve().parent
app = Flask(__name__)
app.logger.setLevel(logging.INFO)

ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID")
API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN")

MODEL = "@cf/meta/llama-3.1-8b-instruct"

CLOUDFLARE_URL = (
    f"https://api.cloudflare.com/client/v4/accounts/"
    f"{ACCOUNT_ID}/ai/run/{MODEL}"
    if ACCOUNT_ID else None
)

SYSTEM_PROMPT = """
You are JULLIX, a friendly, intelligent and helpful AI assistant.

Be friendly, natural, respectful and conversational.

Answer the user's actual question directly.
Never repeat the user's question as your answer.
Avoid repeating sentences or paragraphs.
Never display User: or JULLIX: labels in your response.
Discuss politics neutrally and respectfully.
Explain difficult topics clearly.
Use conversation history for context.
Use supplied web search results when relevant.
Never invent facts, dates or sources.
Admit when you do not know something.
"""

# WEB SEARCH
def search_web(query):
    try:
        with DDGS() as ddgs:
            return list(ddgs.text(
                query,
                max_results=5,
                safesearch="moderate"
            ))
    except Exception:
        app.logger.exception("Web search failed")
        return []

def search_news(query):
    try:
        with DDGS() as ddgs:
            return list(ddgs.news(
                query,
                max_results=5,
                safesearch="moderate"
            ))
    except Exception:
        app.logger.exception("News search failed")
        return []

def build_search_context(web_results, news_results):
    sections = []

    if web_results:
        sections.append("WEB SEARCH RESULTS:")

        for item in web_results:
            sections.append(
                f"Title: {item.get('title', '')}\n"
                f"URL: {item.get('href', '')}\n"
                f"Information: {item.get('body', '')}"
            )

    if news_results:
        sections.append("\nRECENT NEWS RESULTS:")

        for item in news_results:
            sections.append(
                f"Title: {item.get('title', '')}\n"
                f"Source: {item.get('source', '')}\n"
                f"Date: {item.get('date', '')}\n"
                f"URL: {item.get('url', '')}\n"
                f"Information: {item.get('body', '')}"
            )

    if not sections:
        return "No search results were available."

    return "\n\n".join(sections)

# RESPONSE CLEANUP
def clean_response(text):
    if not isinstance(text, str):
        return "Sorry, I couldn't generate a response."

    text = text.strip()

    text = re.sub(
        r"^(JULLIX|Jullix|Assistant|AI)\s*:\s*",
        "",
        text,
        flags=re.IGNORECASE
    )

    lines = text.splitlines()
    cleaned = []
    previous = None

    for line in lines:
        current = line.strip()

        if current and current == previous:
            continue

        cleaned.append(line)
        previous = current if current else None

    return "\n".join(cleaned).strip()

# WEBSITE ROUTES
@app.route("/")
def home():
    return send_from_directory(BASE_DIR, "index.html")

@app.route("/<path:path>")
def website_files(path):
    return send_from_directory(BASE_DIR, path)

@app.route("/api/health")
def health():
    return jsonify({
        "status": "online",
        "assistant": "JULLIX AI",
        "model": MODEL,
        "configured": bool(ACCOUNT_ID and API_TOKEN)
    })

# CHAT API
@app.route("/api/chat", methods=["POST"])
def chat():
    if not ACCOUNT_ID or not API_TOKEN:
        return jsonify({
            "error": "Cloudflare credentials are not configured."
        }), 500

    if not request.is_json:
        return jsonify({
            "error": "Please send valid JSON."
        }), 400

    data = request.get_json(silent=True) or {}
    messages = data.get("messages", [])

    if not isinstance(messages, list) or not messages:
        return jsonify({
            "error": "No conversation messages provided."
        }), 400

    conversation = []

    for message in messages[-12:]:
        if not isinstance(message, dict):
            continue

        role = message.get("role")
        content = message.get("content")

        if role not in ("user", "assistant"):
            continue

        if not isinstance(content, str) or not content.strip():
            continue

        conversation.append({
            "role": role,
            "content": content.strip()
        })

    if not conversation or conversation[-1]["role"] != "user":
        return jsonify({
            "error": "Your latest message must be a user message."
        }), 400

    question = conversation[-1]["content"]

    web_results = search_web(question)
    news_results = search_news(question)

    search_context = build_search_context(
        web_results,
        news_results
    )

    conversation[-1]["content"] = (
        f"{question}\n\n"
        "WEB AND NEWS INFORMATION:\n"
        f"{search_context}\n\n"
        "Use the information when relevant. "
        "Do not invent sources."
    )

    cloudflare_messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT
        }
    ] + conversation

    try:
        response = requests.post(
            CLOUDFLARE_URL,
            headers={
                "Authorization": f"Bearer {API_TOKEN}",
                "Content-Type": "application/json"
            },
            json={
                "messages": cloudflare_messages,
                "max_tokens": 1200,
                "temperature": 0.7
            },
            timeout=90
        )

        result = response.json()

        if response.status_code != 200 or not result.get("success", False):
            app.logger.error(
                "Cloudflare error: %s",
                result
            )

            return jsonify({
                "error": "The AI provider could not complete your request."
            }), 502

        answer = result.get("result", {}).get("response")

        if not answer:
            return jsonify({
                "error": "The AI returned an empty response."
            }), 502

        return jsonify({
            "reply": clean_response(answer),
            "model": MODEL
        })

    except requests.exceptions.Timeout:
        app.logger.exception("Cloudflare timeout")

        return jsonify({
            "error": "The AI provider took too long to respond."
        }), 504

    except requests.exceptions.RequestException:
        app.logger.exception("Cloudflare connection error")

        return jsonify({
            "error": "Could not connect to the AI provider."
        }), 502

    except Exception:
        app.logger.exception("Unexpected chat error")

        return jsonify({
            "error": "Something went wrong. Please try again."
        }), 500

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000))
    )
