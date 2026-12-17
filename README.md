# Kisan Sahayak — AI-Powered Farmer Distress Prediction & Voice Call Support

An end-to-end AI decision-support, crop price forecasting, multilingual voice-assist chatbot, and automated phone calling (Twilio + Interactive Call Simulator) platform for farmers facing climate and economic stress.

## Key Capabilities
1. **AI Farmer Distress Prediction (`app/ml_models.py`)**:
   - Trained on multi-district farmer survey, weather (`rainfall_deviation_pct`, `dry_spell_days`, `heatwave_days`, `soil_moisture_pct`), crop damage, debt-to-income, and market price gap features.
   - Outputs a `0–100` Distress Score, Risk Level (`Low`, `Moderate`, `High`, `Critical`), and human-readable stress drivers.
2. **Crop Price Forecasting (`app/ml_models.py`)**:
   - Random Forest regression over 24-month historical mandi arrivals, MSP benchmarks, seasonality, and rainfall shocks to predict 1–3 month crop prices and warn against distress selling.
3. **Targeted Support & Schemes Engine (`app/knowledge_base.py`)**:
   - Matches farmers to **PMFBY (14447)**, **PM-KISAN (155261)**, **KCC 4% Loans**, **PMKSY Drip Subsidy**, **e-NAM (1800-270-0224)**, **SDRF Relief**, **Kisan Call Centre (1800-180-1551)**, and **Tele-MANAS (14416)**.
4. **Multilingual Voice-Assist Chatbot (`app/chatbot.py`)**:
   - Supports 8 languages (`en`, `hi`, `mr`, `pa`, `te`, `ta`, `kn`, `bn`) with browser speech recognition, server-side `gTTS` audio synthesis + Web Speech fallback, and optional `OPENAI_API_KEY` LLM mode.
5. **Automated Outbound Phone Calls & IVR (`app/telephony.py`)**:
   - **Live Twilio PSTN Calling** using `twilio` REST API + TwiML `<Gather input="dtmf speech">` webhooks (`/api/twilio/voice`, `/api/twilio/gather`, `/api/twilio/status`).
   - **Interactive Call Simulator** built into the dashboard so you can place, hear, and interact with keypad/voice IVR calls immediately without Twilio keys.

## Quick Start
```powershell
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000` in Chrome or Edge (for microphone speech recognition).

## Enabling Real Outbound Phone Calls (Twilio)
1. Copy `.env.example` to `.env` and fill in `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER`.
2. Expose your local server with HTTPS (e.g., `ngrok http 8000`) and set `PUBLIC_BASE_URL=https://your-id.ngrok-free.app`.
3. Trigger a call from the **Phone Call & IVR** tab or say **"Call me on my phone now"** in the Voice Chatbot.
