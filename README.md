# Jullix AI — starter project

A pink-and-white AI assistant starter with a responsive website and installable PWA experience for Android.

## What's included

- Responsive chat interface
- Conversation history saved in the current browser
- Voice-to-text input where the browser supports Web Speech API
- PWA manifest and service worker for installability
- Python Flask backend
- Gemini API connection with the key kept on the server

## Important notes

- The Android experience in this starter is an installable Progressive Web App (PWA), not yet a Play Store APK. On Android, open the deployed HTTPS website in a supported browser and choose **Install app** or **Add to Home screen**.
- The backend must be hosted somewhere that runs Python. GitHub Pages alone only hosts static files and cannot run this Flask backend.
- Free AI access has provider-specific model availability, quotas, and usage limits. Check the provider's current terms and age requirements. Ask a parent or guardian to help with any account setup if required.
- Do not put an API key in `frontend/app.js`, HTML, CSS, or a public GitHub repository.

## Run locally

1. Install Python 3.10 or newer.
2. Open a terminal in the `backend` folder.
3. Create and activate a virtual environment:
   - Windows: `py -m venv .venv` then `.venv\\Scripts\\activate`
   - macOS/Linux: `python3 -m venv .venv` then `source .venv/bin/activate`
4. Install dependencies: `pip install -r requirements.txt`
5. Copy `.env.example` to `.env` and set `GEMINI_API_KEY`.
6. Start the server: `python app.py`
7. Open `http://localhost:5000`.

Without an API key, the interface loads but chat replies show a setup message.

## Deployment outline

Deploy the whole project to a Python-capable host:
- Build/install command: `pip install -r backend/requirements.txt`
- Start command: `gunicorn --chdir backend app:app`
- Add `GEMINI_API_KEY` and (optionally) `GEMINI_MODEL` as private environment variables in the host dashboard.
- The app serves the frontend from the same origin, which avoids needing browser CORS configuration.

Use the HTTPS URL from your host to install the PWA on Android.

## Current starter limitations

- Conversation history is stored only in the visitor's browser; it is not synced across devices or accounts.
- Voice input depends on browser support and permission.
- Voice replies, generated images, sign-in, cloud-synced memory, and a native Play Store package are not included yet. They can be added in later stages.
