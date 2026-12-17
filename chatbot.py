"""Multilingual Voice-Assist Chatbot engine for farmers."""

from __future__ import annotations

import os
import re
from typing import Any

from deep_translator import GoogleTranslator

from app.knowledge_base import (
    GOVERNMENT_SCHEMES,
    HELPLINES,
    SUPPORTED_LANGUAGES,
    build_support_recommendations,
)
from app.ml_models import predictor

try:
    from openai import OpenAI
except Exception:
    OpenAI = None  # type: ignore


def safe_translate(text: str, target_lang: str, source_lang: str = "auto") -> str:
    """Translate text cleanly with offline/network-error fallback."""
    if not text or target_lang == "en" and source_lang == "en":
        return text
    if target_lang not in SUPPORTED_LANGUAGES:
        return text
    try:
        translated = GoogleTranslator(source=source_lang, target=target_lang).translate(text)
        return translated or text
    except Exception:
        return text


class FarmerVoiceChatbot:
    """Context-aware multilingual chatbot supporting voice input, scheme lookup, price forecasts, and call triggers."""

    def __init__(self) -> None:
        self._openai_client = None
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if api_key and OpenAI is not None:
            try:
                self._openai_client = OpenAI(api_key=api_key)
            except Exception:
                self._openai_client = None

    def reply(
        self,
        message: str,
        language: str = "en",
        farmer_id: str | None = None,
        farmer_override: dict[str, Any] | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        lang = language if language in SUPPORTED_LANGUAGES else "en"
        raw_msg = message.strip()
        if not raw_msg:
            greeting = "Namaste! How can I help you today with weather, crop prices, crop damage, loans, or government schemes?"
            return {
                "reply_en": greeting,
                "reply_localized": safe_translate(greeting, lang) if lang != "en" else greeting,
                "language": lang,
                "intent": "greeting",
                "suggested_action": None,
                "quick_replies": self._quick_replies(),
            }

        # Normalize incoming message to English for accurate intent/entity detection
        msg_en = safe_translate(raw_msg, "en", source_lang="auto") if lang != "en" else raw_msg
        lower = msg_en.lower()

        # Resolve farmer context
        profile = self._resolve_farmer(farmer_id, farmer_override)
        distress = predictor.predict_farmer_distress(profile) if profile else None
        crop_name = self._extract_crop(lower) or (profile["primary_crop"] if profile else "Cotton")
        state_name = profile["state"] if profile else "Maharashtra"
        district_name = profile.get("district") if profile else None
        price_forecast = predictor.predict_crop_price(state_name, crop_name, district_name, horizon_months=3)

        intent = self._detect_intent(lower)
        suggested_action: dict[str, Any] | None = None

        # Optional LLM enhancement if OPENAI_API_KEY is set
        if self._openai_client is not None and intent not in ("trigger_call",):
            llm_text = self._try_openai_reply(msg_en, profile, distress, price_forecast, history)
            if llm_text:
                localized = safe_translate(llm_text, lang) if lang != "en" else llm_text
                return {
                    "reply_en": llm_text,
                    "reply_localized": localized,
                    "language": lang,
                    "intent": intent,
                    "suggested_action": suggested_action,
                    "farmer_id": profile.get("farmer_id") if profile else None,
                    "quick_replies": self._quick_replies(),
                }

        reply_en, suggested_action = self._build_deterministic_reply(
            intent=intent,
            msg_en=lower,
            profile=profile,
            distress=distress,
            price_forecast=price_forecast,
            crop_name=crop_name,
        )

        reply_localized = safe_translate(reply_en, lang) if lang != "en" else reply_en
        return {
            "reply_en": reply_en,
            "reply_localized": reply_localized,
            "language": lang,
            "intent": intent,
            "suggested_action": suggested_action,
            "farmer_id": profile.get("farmer_id") if profile else None,
            "quick_replies": self._quick_replies(),
        }

    def _resolve_farmer(
        self, farmer_id: str | None, farmer_override: dict[str, Any] | None
    ) -> dict[str, Any] | None:
        if farmer_override:
            return farmer_override
        df = predictor.farmers_df
        if farmer_id:
            match = df[df["farmer_id"] == farmer_id]
            if not match.empty:
                return match.iloc[0].to_dict()
        return df.iloc[0].to_dict() if not df.empty else None

    @staticmethod
    def _extract_crop(text: str) -> str | None:
        crop_aliases = {
            "cotton": "Cotton",
            "kapas": "Cotton",
            "soybean": "Soybean",
            "soya": "Soybean",
            "rice": "Paddy (Rice)",
            "paddy": "Paddy (Rice)",
            "dhan": "Paddy (Rice)",
            "wheat": "Wheat",
            "gehu": "Wheat",
            "onion": "Onion",
            "pyaz": "Onion",
            "kanda": "Onion",
            "tur": "Tur (Arhar)",
            "arhar": "Tur (Arhar)",
            "maize": "Maize",
            "corn": "Maize",
            "makka": "Maize",
            "sugarcane": "Sugarcane",
            "ganna": "Sugarcane",
            "tomato": "Tomato",
            "tamatar": "Tomato",
            "groundnut": "Groundnut",
            "peanut": "Groundnut",
        }
        for key, canonical in crop_aliases.items():
            if re.search(rf"\b{re.escape(key)}\b", text):
                return canonical
        return None

    @staticmethod
    def _detect_intent(text: str) -> str:
        if any(k in text for k in ("call me", "phone call", "make a call", "ring me", "dial", "call farmer")):
            return "trigger_call"
        if any(k in text for k in ("suicide", "hopeless", "give up", "depressed", "mental", "panic", "crisis", "helpline")):
            return "crisis_helpline"
        if any(k in text for k in ("damage", "hail", "flood", "destroyed", "lost crop", "insurance", "pmfby", "claim")):
            return "crop_damage"
        if any(k in text for k in ("price", "mandi", "rate", "msp", "market", "sell", "enam", "forecast")):
            return "crop_price"
        if any(k in text for k in ("rain", "drought", "weather", "monsoon", "climate", "heat", "dry spell", "irrigation", "drip")):
            return "climate_weather"
        if any(k in text for k in ("loan", "debt", "credit", "kcc", "money", "bank", "emi", "interest", "financial")):
            return "financial_debt"
        if any(k in text for k in ("scheme", "yojana", "subsidy", "government", "pm kisan", "pm-kisan", "eligibility")):
            return "schemes"
        if any(k in text for k in ("distress", "risk", "score", "status", "assessment", "my profile", "predict")):
            return "distress_status"
        return "general_guidance"

    def _build_deterministic_reply(
        self,
        intent: str,
        msg_en: str,
        profile: dict[str, Any] | None,
        distress: dict[str, Any] | None,
        price_forecast: dict[str, Any],
        crop_name: str,
    ) -> tuple[str, dict[str, Any] | None]:
        name = profile["name"] if profile else "Farmer Friend"
        district = profile["district"] if profile else "your district"
        state = profile["state"] if profile else "your state"

        if intent == "trigger_call":
            phone = profile.get("phone", "") if profile else ""
            return (
                f"Sure {name}! I am initiating a personalized voice advisory phone call to {phone or 'your registered number'} "
                f"with your {distress['distress_level'] if distress else 'current'} distress assessment, {crop_name} price outlook, "
                "and scheme guidance. You can also answer interactive keypad options (1-4 or 9) during the call.",
                {"type": "initiate_phone_call", "farmer_id": profile.get("farmer_id") if profile else None, "phone": phone},
            )

        if intent == "crisis_helpline":
            return (
                f"I hear you, {name}, and you are not alone. Support is available right now, 24x7 and free:\n"
                "• Tele-MANAS Mental Health & Crisis Support: Call 14416 (confidential counseling in your language).\n"
                "• Kisan Call Centre: Call 1800-180-1551 for immediate agricultural & relief guidance.\n"
                "• PMFBY Crop Loss Helpline: Call 14447.\n"
                "Would you like me to place an automated support call to you or open your financial & relief options?",
                {"type": "show_helplines"},
            )

        if intent == "crop_damage":
            dmg = profile.get("crop_damage_pct", 0) if profile else 0
            has_ins = bool(profile.get("has_pmfby_insurance", 0)) if profile else False
            ins_note = (
                "You are enrolled in PMFBY insurance. Report crop damage within 72 hours by calling 14447 or using the PMFBY Crop Insurance App with geo-tagged photos."
                if has_ins
                else "You are currently NOT enrolled in PMFBY. Immediately submit a crop loss request to your local Patwari / Agriculture Officer for SDRF disaster relief (available for >=33% crop loss), and enroll in PMFBY before the next season cutoff."
            )
            return (
                f"For {crop_name} crop damage in {district} (recorded damage: {dmg:.0f}%): {ins_note} "
                "For agronomic recovery advice on surviving plants, call Kisan Call Centre at 1800-180-1551.",
                {"type": "open_tab", "tab": "schemes"},
            )

        if intent == "crop_price":
            f3 = price_forecast["forecasts"][-1]["predicted_price_inr"]
            curr = price_forecast["current_mandi_price_inr"]
            msp = price_forecast["msp_inr_quintal"]
            msp_text = f"MSP is ₹{msp:,.0f}/quintal. " if msp > 0 else ""
            return (
                f"{crop_name} price forecast for {state} ({district}): Current mandi rate is ₹{curr:,.0f}/quintal. "
                f"{msp_text}Our ML model forecasts ₹{f3:,.0f}/quintal in 3 months ({price_forecast['projected_change_pct']:+.1f}%, "
                f"Outlook: {price_forecast['outlook']}). {price_forecast['market_advice']} "
                "Check live mandi bids on e-NAM (1800-270-0224).",
                {"type": "open_tab", "tab": "prices"},
            )

        if intent == "climate_weather":
            rain_dev = profile.get("rainfall_deviation_pct", -15) if profile else -15
            dry = profile.get("dry_spell_days", 14) if profile else 14
            soil = profile.get("soil_moisture_pct", 36) if profile else 36
            irrig = bool(profile.get("irrigation_access", 0)) if profile else False
            advice = (
                "Because rainfall is below normal, conserve soil moisture using crop-residue mulching, schedule life-saving irrigation at critical flowering/grain-filling stages, and apply for PMKSY micro-irrigation (45–55% drip/sprinkler subsidy)."
                if rain_dev < 0
                else "With excess rainfall, clear field drainage trenches immediately to avoid root rot and watch for fungal outbreaks."
            )
            irrig_txt = "You have irrigation access." if irrig else "Since your farm is rainfed, prioritize PMKSY micro-irrigation subsidy and drought-tolerant varieties."
            return (
                f"Climate update for {district}, {state}: Rainfall deviation is {rain_dev:+.1f}%, dry-spell streak is {dry} days, "
                f"and soil moisture is {soil:.0f}%. {irrig_txt} {advice}",
                None,
            )

        if intent == "financial_debt":
            debt = profile.get("debt_inr", 0) if profile else 0
            income = profile.get("annual_income_inr", 1) if profile else 1
            overdue = profile.get("loan_overdue_months", 0) if profile else 0
            has_kcc = bool(profile.get("has_kcc", 0)) if profile else False
            return (
                f"Financial support for {name}: Recorded debt is ₹{debt:,.0f} against annual income ₹{income:,.0f} "
                f"({overdue} months overdue). "
                f"{'You already have a KCC card — ask your bank branch for crop-loss loan restructuring/rescheduling under RBI norms.' if has_kcc else 'Apply for a Kisan Credit Card (KCC) to replace high-interest loans with 4% subsidized institutional credit (collateral-free up to ₹1.6 lakh).'} "
                "Also verify your ₹6,000/year PM-KISAN installments on helpline 155261.",
                {"type": "open_tab", "tab": "schemes"},
            )

        if intent == "schemes":
            if profile and distress:
                recs = build_support_recommendations(profile, distress, price_forecast)
                top_schemes = recs["matched_schemes"][:3]
            else:
                top_schemes = GOVERNMENT_SCHEMES[:3]
            lines = [f"Top government schemes matched for {name} ({district}):"]
            for s in top_schemes:
                lines.append(f"• {s['name']}: {s['benefit']} How to apply: {s['how_to_apply']}")
            return "\n".join(lines), {"type": "open_tab", "tab": "schemes"}

        if intent == "distress_status" and profile and distress:
            drivers = ", ".join(d["category"] for d in distress["top_risk_factors"][:3]) or "low risk indicators"
            return (
                f"AI Distress Assessment for {name} ({district}, {crop_name}): "
                f"Score is {distress['distress_score']}/100 ({distress['distress_level']} Risk). "
                f"Key stress drivers: {drivers}. "
                "Ask me about 'crop prices', 'government schemes', 'crop damage', or say 'call me' for an automated voice call!",
                None,
            )

        # General guidance
        helpline_txt = "; ".join(f"{h['name']}: {h['number']}" for h in HELPLINES[:3])
        return (
            f"Namaste {name}! I am your Kisan Sahayak Voice Assistant. "
            f"For {district} ({crop_name}), your current predicted distress level is "
            f"{distress['distress_level'] if distress else 'Moderate'} ({distress['distress_score'] if distress else 45}/100). "
            f"You can ask me about rainfall/weather alerts, {crop_name} mandi price forecasts, debt/KCC loans, "
            f"PMFBY crop damage claims, or say 'call me' to receive an interactive phone call. Key helplines: {helpline_txt}.",
            None,
        )

    def _try_openai_reply(
        self,
        msg_en: str,
        profile: dict[str, Any] | None,
        distress: dict[str, Any] | None,
        price_forecast: dict[str, Any],
        history: list[dict[str, str]] | None,
    ) -> str | None:
        if self._openai_client is None:
            return None
        try:
            model_name = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
            sys_prompt = (
                "You are Kisan Sahayak, a compassionate, practical AI voice assistant for Indian farmers facing economic and climate stress. "
                "Keep answers concise (under 110 words) so they sound clear when spoken aloud over voice or phone. "
                f"Farmer context: {profile}. Distress prediction: {distress}. Crop price forecast: {price_forecast}. "
                "Always include concrete scheme names (PMFBY 14447, PM-KISAN 155261, KCC 4% loan, PMKSY, e-NAM) or helplines (Kisan Call Centre 1800-180-1551, Tele-MANAS 14416) when relevant."
            )
            messages: list[dict[str, str]] = [{"role": "system", "content": sys_prompt}]
            if history:
                for turn in history[-6:]:
                    if turn.get("role") in ("user", "assistant") and turn.get("content"):
                        messages.append({"role": turn["role"], "content": turn["content"]})
            messages.append({"role": "user", "content": msg_en})
            resp = self._openai_client.chat.completions.create(model=model_name, messages=messages, max_tokens=240)
            return resp.choices[0].message.content or None
        except Exception:
            return None

    @staticmethod
    def _quick_replies() -> list[str]:
        return [
            "What is my distress risk score?",
            "Predict my crop price for next 3 months",
            "Which government schemes am I eligible for?",
            "My crop was damaged by irregular rain",
            "Help with farm loan and debt",
            "Call me on my phone now",
        ]


chatbot = FarmerVoiceChatbot()
