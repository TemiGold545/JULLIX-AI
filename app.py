
import os
import re
import logging
from pathlib import Path

import requests
from ddgs import DDGS
from flask import Flask, request, jsonify, send_from_directory

# --------------------------------------------------
# JULLIX AI CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent

app = Flask(__name__)
app.logger.setLevel(logging.INFO)

ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID")
API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN")

MODEL = os.getenv(
    "CLOUDFLARE_MODEL",
    "@cf/google/gemma-4-26b-a4b-it"
)

CLOUDFLARE_URL = (
    f"https://api.cloudflare.com/client/v4/accounts/"
    f"{ACCOUNT_ID}/ai/run/{MODEL}"
    if ACCOUNT_ID else None
)

SYSTEM_PROMPT = """
You are JULLIX, a friendly, helpful and intelligent AI assistant.

PERSONALITY:
- Be friendly, respectful, natural and conversational.
- Explain things clearly and accurately.
- Be helpful with schoolwork, technology, creativity and general questions.

ANSWERING RULES:
- Answer the user's actual question directly.
- Never repeat the user's question as your answer.
- Do not repeat the same sentence or paragraph unnecessarily.
- Do not display labels such as User: or JULLIX: in your answer.
- Do not invent facts, dates, events or sources.
- If you are uncertain, say so honestly.
- Discuss political topics neutrally and respectfully.
- Use the conversation history to understand follow-up questions.
- Use supplied search results when they are relevant.
- Clearly distinguish current information from older information.
- If search results do not answer a question, explain that honestly.
- Never claim that you searched the web if no search results were supplied.

Keep answers useful, clear and appropriately detailed.
"""

# --------------------------------------------------
# WEB SEARCH
# --------------------------------------------------

def search_web(query):
    try:
        with DDGS() as ddgs:
            return list(
                ddgs.text(
                    query,
                    max_results=5,
                    safesearch="moderate"
                )
            )
    except Exception:
        app.logger.exception("Web search failed")
        return []


def search_news(query):
    try:
        with DDGS() as ddgs:
            return list(
                ddgs.news(
                    query,
                    max_results=5,
                    safesearch="moderate"
                )
            )
    except Exception:
        app.logger.exception("News search failed")
        return []


def build_search_context(web_results, news_results):
    sections = []

    if web_results:
        sections.append("WEB SEARCH RESULTS:")

        for item in web_results:
            title = item.get("title", "Untitled")
            url = item.get("href", "")
            body = item.get("body", "")

            sections.append(
                f"Title: {title}\n"
                f"URL: {url}\n"
                f"Information: {body}"
            )

    if news_results:
        sections.append("\nRECENT NEWS RESULTS:")

        for item in news_results:
            title = item.get("title", "Untitled")
            url = item.get("url", "")
            date = item.get("date", "")
            source = item.get("source", "")
            body = item.get("body", "")

            sections.append(
                f"Title: {title}\n"
                f"Source: {source}\n"
                f"Date: {date}\n"
                f"URL: {url}\n"
                f"Information: {body}"
            )

    if not sections:
        return (
            "No web or news search results were available. "
            "Do not pretend that a search was successful."
        )

    return "\n\n".join(sections)


# --------------------------------------------------
# RESPONSE CLEANUP
# --------------------------------------------------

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
    cleaned_lines = []
    previous = None

    for line in lines:
        current = line.strip()

        if current and current == previous:
            continue

        cleaned_lines.append(line)
        previous = current if current else None

    return "\n".join(cleaned_lines).strip()


# --------------------------------------------------
# WEBSITE ROUTES
# --------------------------------------------------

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


# --------------------------------------------------
# CHAT API
# --------------------------------------------------

@app.route("/api/chat", methods=["POST"])
def chat():
    if not ACCOUNT_ID or not API_TOKEN:
        return jsonify({
            "error": "JULLIX AI is not configured. Check the server environment settings."
        }), 500

    if not request.is_json:
        return jsonify({
            "error": "Please send a valid JSON request."
        }), 400

    data = request.get_json(silent=True) or {}
    messages = data.get("messages", [])

    if not isinstance(messages, list) or not messages:
        return jsonify({
            "error": "No conversation messages were provided."
        }), 400

    # Keep the most recent conversation messages.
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

    # Search the web and recent news.
    web_results = search_web(question)
    news_results = search_news(question)

    search_context = build_search_context(
        web_results,
        news_results
    )

    # Add search information to the latest user message.
    conversation[-1]["content"] = (
        f"{question}\n\n"
        "Additional information from web and news searches:\n"
        f"{search_context}\n\n"
        "Use these results when relevant. "
        "Do not invent or misrepresent sources."
    )

    cloudflare_messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT
        }
    ]

    cloudflare_messages.extend(conversation)

    # Send the conversation to Cloudflare Workers AI.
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
                "error": "The AI provider could not complete your request. Please try again later."
            }), 502

        answer = result.get("result", {}).get("response")

        if not answer:
            app.logger.error("Empty AI response: %s", result)

            return jsonify({
                "error": "JULLIX received an empty response. Please try again."
            }), 502

        answer = clean_response(answer)

        return jsonify({
            "reply": answer,
            "model": MODEL
        })

    except requests.exceptions.Timeout:
        app.logger.exception("Cloudflare request timed out")

        return jsonify({
            "error": "JULLIX took too long to respond. Please try again."
        }), 504

    except requests.exceptions.RequestException:
        app.logger.exception("Cloudflare connection failed")

        return jsonify({
            "error": "Could not connect to the AI provider. Please check the connection."
        }), 502

    except ValueError:
        app.logger.exception("Invalid response from Cloudflare")

        return jsonify({
            "error": "The AI provider returned an invalid response."
        }), 502

    except Exception:
        app.logger.exception("Unexpected chat error")

        return jsonify({
            "error": "Something went wrong. Please try again."
        }), 500


# --------------------------------------------------
# START SERVER
# --------------------------------------------------

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000))
    )

