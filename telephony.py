"""Twilio outbound phone calling, TwiML IVR webhooks, and Interactive Call Simulator."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
import sqlite3
from pathlib import Path
from typing import Any
import uuid

from twilio.rest import Client as TwilioClient
from twilio.twiml.voice_response import Gather, VoiceResponse

from app.chatbot import chatbot, safe_translate
from app.knowledge_base import SUPPORTED_LANGUAGES
from app.ml_models import predictor

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "farmer_support.db"


def _get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS call_logs (
                call_id TEXT PRIMARY KEY,
                farmer_id TEXT,
                farmer_name TEXT,
                phone_number TEXT,
                language TEXT,
                distress_score REAL,
                distress_level TEXT,
                mode TEXT,
                twilio_call_sid TEXT,
                status TEXT,
                selected_option TEXT,
                transcript TEXT,
                farmer_context_json TEXT,
                created_at TEXT
            )
            """
        )
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(call_logs)").fetchall()}
        if "farmer_context_json" not in cols:
            conn.execute("ALTER TABLE call_logs ADD COLUMN farmer_context_json TEXT")
        conn.commit()


def twilio_is_configured() -> bool:
    return all(
        os.getenv(k, "").strip()
        for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_PHONE_NUMBER")
    )


def get_twilio_status() -> dict[str, Any]:
    configured = twilio_is_configured()
    public_url = os.getenv("PUBLIC_BASE_URL", "http://localhost:8000").strip()
    is_public_https = public_url.startswith("https://")
    return {
        "twilio_configured": configured,
        "twilio_phone_number": os.getenv("TWILIO_PHONE_NUMBER", "").strip() or None,
        "public_base_url": public_url,
        "webhooks_ready_for_pstn": configured and is_public_https,
        "note": (
            "Twilio credentials configured and ready for live PSTN calls."
            if configured and is_public_https
            else "Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_PHONE_NUMBER, and an HTTPS PUBLIC_BASE_URL (e.g. ngrok) in .env for real PSTN calls. Interactive Call Simulator is active right now."
        ),
    }


def _resolve_farmer_context(farmer_id: str | None, custom_farmer: dict[str, Any] | None = None) -> dict[str, Any]:
    if custom_farmer:
        profile = dict(custom_farmer)
    else:
        df = predictor.farmers_df
        match = df[df["farmer_id"] == farmer_id] if farmer_id else df.head(1)
        profile = match.iloc[0].to_dict() if not match.empty else {
            "farmer_id": "CUSTOM",
            "name": "Farmer Friend",
            "phone": "+919999999999",
            "state": "Maharashtra",
            "district": "Yavatmal",
            "preferred_language": "hi",
            "primary_crop": "Cotton",
        }
    distress = predictor.predict_farmer_distress(profile)
    price = predictor.predict_crop_price(
        profile.get("state", "Maharashtra"),
        profile.get("primary_crop", "Cotton"),
        profile.get("district"),
    )
    return {"profile": profile, "distress": distress, "price": price}


def build_ivr_greeting(ctx: dict[str, Any], language: str) -> str:
    p = ctx["profile"]
    d = ctx["distress"]
    pr = ctx["price"]
    lang = language if language in SUPPORTED_LANGUAGES else "en"

    msg_en = (
        f"Namaste {p['name']}. This is an automated Kisan Sahayak distress support call for {p['district']}. "
        f"Your farm distress score is {d['distress_score']:.0f} out of 100, which is {d['distress_level']} risk. "
        f"Current {p['primary_crop']} price is {pr['current_mandi_price_inr']:.0f} rupees per quintal. "
        "Press 1 for crop damage and insurance claim help. "
        "Press 2 for 3 month crop price forecast. "
        "Press 3 for KCC loans and government schemes. "
        "Press 4 for rainfall and climate advisory. "
        "Press 9 to connect with emergency helpline 14416, or speak your question after the beep."
    )
    return safe_translate(msg_en, lang) if lang != "en" else msg_en


def build_ivr_option_response(ctx: dict[str, Any], digit: str | None, speech: str | None, language: str) -> tuple[str, str, bool]:
    """Return (localized_spoken_text, action_label, should_hangup)."""
    p = ctx["profile"]
    d = ctx["distress"]
    pr = ctx["price"]
    lang = language if language in SUPPORTED_LANGUAGES else "en"

    if digit == "1":
        action = "1: Crop Damage & PMFBY"
        en_text = (
            f"Crop damage recorded is {p.get('crop_damage_pct', 0):.0f} percent. "
            "If you have PMFBY crop insurance, call 14447 within 72 hours to register your loss. "
            "If uninsured, submit a Panchnama request to your local Patwari for SDRF disaster relief. "
            "Press 0 to return to the main menu, or press 9 for live helpline info."
        )
        return (safe_translate(en_text, lang) if lang != "en" else en_text), action, False

    if digit == "2":
        action = "2: Crop Price Forecast"
        f3 = pr["forecasts"][-1]["predicted_price_inr"]
        en_text = (
            f"For {p['primary_crop']} in {p['state']}, current mandi rate is {pr['current_mandi_price_inr']:.0f} rupees. "
            f"Our AI predicts {f3:.0f} rupees per quintal in 3 months, a {pr['projected_change_pct']:+.1f} percent change. "
            f"Outlook is {pr['outlook']}. Check e-NAM rates on 1800 270 0224 before selling. "
            "Press 0 for main menu."
        )
        return (safe_translate(en_text, lang) if lang != "en" else en_text), action, False

    if digit == "3":
        action = "3: Financial & Schemes"
        en_text = (
            "You are eligible for 4 percent interest crop loans under Kisan Credit Card, "
            "6000 rupees yearly under PM KISAN helpline 155261, and 55 percent drip irrigation subsidy under PMKSY. "
            "Visit your nearest Common Service Centre or bank with Aadhaar and land records. "
            "Press 0 for main menu."
        )
        return (safe_translate(en_text, lang) if lang != "en" else en_text), action, False

    if digit == "4":
        action = "4: Climate & Weather Advisory"
        rain_dev = p.get("rainfall_deviation_pct", 0)
        dry = p.get("dry_spell_days", 0)
        en_text = (
            f"In {p['district']}, rainfall deviation is {rain_dev:+.0f} percent with {dry} dry spell days. "
            "Use crop residue mulching to hold soil moisture, avoid urea during dry spells, and call Kisan Call Centre 1800 180 1551 for local seed advice. "
            "Press 0 for main menu."
        )
        return (safe_translate(en_text, lang) if lang != "en" else en_text), action, False

    if digit == "9":
        action = "9: Emergency & Tele-MANAS Helpline"
        en_text = (
            "Please stay strong. For immediate free counseling, call Tele-MANAS at 14416. "
            "For agriculture experts, call Kisan Call Centre at 1800 180 1551. "
            "For crop insurance claims, call 14447. Wishing you strength and good health. Goodbye."
        )
        return (safe_translate(en_text, lang) if lang != "en" else en_text), action, True

    if digit == "0":
        return build_ivr_greeting(ctx, lang), "0: Repeat Menu", False

    if speech:
        bot_resp = chatbot.reply(message=speech, language=lang, farmer_override=p)
        spoken = f"{bot_resp['reply_localized']} Press 0 for main menu or 9 for emergency helplines."
        return spoken, f"Voice: {speech[:60]}", False

    en_fallback = "Sorry, I did not catch that. Press 1 for crop damage, 2 for prices, 3 for schemes, 4 for weather, or 9 for helpline."
    return (safe_translate(en_fallback, lang) if lang != "en" else en_fallback), "Invalid Input", False


def initiate_outbound_call(
    phone_number: str,
    farmer_id: str | None = None,
    language: str = "en",
    prefer_real_twilio: bool = True,
    custom_farmer: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Trigger a real Twilio outbound call when configured, or launch an interactive simulator call."""
    init_db()
    ctx = _resolve_farmer_context(farmer_id, custom_farmer)
    p = ctx["profile"]
    d = ctx["distress"]
    lang = language if language in SUPPORTED_LANGUAGES else p.get("preferred_language", "en")
    target_phone = phone_number.strip() or str(p.get("phone", "+919999999999"))

    call_id = f"CALL-{uuid.uuid4().hex[:10].upper()}"
    greeting_text = build_ivr_greeting(ctx, lang)
    now_iso = datetime.now(timezone.utc).isoformat()

    mode = "simulator"
    twilio_sid = None
    status = "in-progress (simulator)"
    warning = None

    if prefer_real_twilio and twilio_is_configured():
        public_base = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
        if public_base.startswith("https://"):
            try:
                client = TwilioClient(
                    os.getenv("TWILIO_ACCOUNT_SID"),
                    os.getenv("TWILIO_AUTH_TOKEN"),
                )
                voice_url = f"{public_base}/api/twilio/voice?call_id={call_id}&farmer_id={p.get('farmer_id', '')}&lang={lang}"
                status_url = f"{public_base}/api/twilio/status?call_id={call_id}"
                tw_call = client.calls.create(
                    to=target_phone,
                    from_=os.getenv("TWILIO_PHONE_NUMBER"),
                    url=voice_url,
                    status_callback=status_url,
                    status_callback_event=["initiated", "ringing", "answered", "completed"],
                )
                mode = "twilio"
                twilio_sid = tw_call.sid
                status = tw_call.status or "queued"
            except Exception as exc:
                warning = f"Twilio API error ({exc}); started Interactive Call Simulator instead."
        else:
            warning = "PUBLIC_BASE_URL must be an HTTPS URL (e.g. ngrok) for Twilio webhooks; started Interactive Call Simulator instead."

    transcript = f"[SYSTEM GREETING]: {greeting_text}"
    farmer_ctx_json = json.dumps(p, default=str) if custom_farmer else None
    with _get_conn() as conn:
        conn.execute(
            """
            INSERT INTO call_logs (
                call_id, farmer_id, farmer_name, phone_number, language,
                distress_score, distress_level, mode, twilio_call_sid,
                status, selected_option, transcript, farmer_context_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                call_id,
                str(p.get("farmer_id", "CUSTOM")),
                str(p.get("name", "Farmer")),
                target_phone,
                lang,
                float(d["distress_score"]),
                str(d["distress_level"]),
                mode,
                twilio_sid,
                status,
                "Greeting Played",
                transcript,
                farmer_ctx_json,
                now_iso,
            ),
        )
        conn.commit()

    return {
        "call_id": call_id,
        "mode": mode,
        "status": status,
        "twilio_call_sid": twilio_sid,
        "phone_number": target_phone,
        "farmer_id": p.get("farmer_id"),
        "farmer_name": p.get("name"),
        "language": lang,
        "distress_score": d["distress_score"],
        "distress_level": d["distress_level"],
        "greeting_text": greeting_text,
        "warning": warning,
    }


def process_ivr_turn(call_id: str, digit: str | None = None, speech: str | None = None) -> dict[str, Any]:
    """Advance an IVR call (used by both simulator API and Twilio webhooks)."""
    init_db()
    with _get_conn() as conn:
        row = conn.execute("SELECT * FROM call_logs WHERE call_id = ?", (call_id,)).fetchone()
    if not row:
        return {"error": "Call ID not found", "call_id": call_id}

    custom_ctx = json.loads(row["farmer_context_json"]) if row["farmer_context_json"] else None
    ctx = _resolve_farmer_context(row["farmer_id"], custom_farmer=custom_ctx)
    spoken_text, action_label, should_hangup = build_ivr_option_response(
        ctx=ctx,
        digit=digit.strip() if digit else None,
        speech=speech.strip() if speech else None,
        language=row["language"],
    )

    user_input_label = f"DTMF '{digit}'" if digit else f"Speech '{speech}'"
    updated_transcript = f"{row['transcript']}\n[FARMER ({user_input_label})]: {action_label}\n[SYSTEM]: {spoken_text}"
    new_status = "completed" if should_hangup else row["status"]

    with _get_conn() as conn:
        conn.execute(
            """
            UPDATE call_logs
            SET selected_option = ?, transcript = ?, status = ?
            WHERE call_id = ?
            """,
            (action_label, updated_transcript, new_status, call_id),
        )
        conn.commit()

    return {
        "call_id": call_id,
        "action_label": action_label,
        "spoken_text": spoken_text,
        "language": row["language"],
        "should_hangup": should_hangup,
        "status": new_status,
    }


def render_twiml_greeting(call_id: str, farmer_id: str | None, language: str) -> str:
    """Build TwiML XML for initial Twilio call answer."""
    init_db()
    custom_ctx = None
    with _get_conn() as conn:
        row = conn.execute("SELECT farmer_context_json FROM call_logs WHERE call_id = ?", (call_id,)).fetchone()
        if row and row["farmer_context_json"]:
            custom_ctx = json.loads(row["farmer_context_json"])
    ctx = _resolve_farmer_context(farmer_id, custom_farmer=custom_ctx)
    lang = language if language in SUPPORTED_LANGUAGES else "en"
    lang_meta = SUPPORTED_LANGUAGES[lang]
    greeting = build_ivr_greeting(ctx, lang)

    resp = VoiceResponse()
    gather = Gather(
        input="dtmf speech",
        num_digits=1,
        timeout=6,
        language=lang_meta["bcp47"],
        action=f"/api/twilio/gather?call_id={call_id}&lang={lang}",
        method="POST",
    )
    gather.say(greeting, voice=lang_meta["twilio_voice"], language=lang_meta["bcp47"])
    resp.append(gather)
    resp.say(
        "No input received. Please call Kisan Call Centre 1800 180 1551 anytime. Goodbye.",
        voice=lang_meta["twilio_voice"],
    )
    return str(resp)


def render_twiml_gather(call_id: str, digit: str | None, speech: str | None, language: str) -> str:
    """Process DTMF or Speech from Twilio and return next TwiML XML."""
    result = process_ivr_turn(call_id=call_id, digit=digit, speech=speech)
    lang = result.get("language", language)
    lang_meta = SUPPORTED_LANGUAGES.get(lang, SUPPORTED_LANGUAGES["en"])
    spoken = result.get("spoken_text", "Thank you for calling Kisan Sahayak.")

    resp = VoiceResponse()
    if result.get("should_hangup"):
        resp.say(spoken, voice=lang_meta["twilio_voice"], language=lang_meta["bcp47"])
        resp.hangup()
        return str(resp)

    gather = Gather(
        input="dtmf speech",
        num_digits=1,
        timeout=6,
        language=lang_meta["bcp47"],
        action=f"/api/twilio/gather?call_id={call_id}&lang={lang}",
        method="POST",
    )
    gather.say(spoken, voice=lang_meta["twilio_voice"], language=lang_meta["bcp47"])
    resp.append(gather)
    resp.hangup()
    return str(resp)


def update_twilio_call_status(call_id: str, call_status: str) -> None:
    init_db()
    with _get_conn() as conn:
        conn.execute("UPDATE call_logs SET status = ? WHERE call_id = ?", (call_status, call_id))
        conn.commit()


def list_call_logs(limit: int = 30) -> list[dict[str, Any]]:
    init_db()
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM call_logs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]
