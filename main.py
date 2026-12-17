"""FastAPI application for the AI-Powered Farmer Distress Prediction & Voice Call Support System."""

from __future__ import annotations

from contextlib import asynccontextmanager
import io
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, Form, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from gtts import gTTS
from pydantic import BaseModel, Field

from app.chatbot import chatbot
from app.data_generator import CROPS, REGIONS
from app.knowledge_base import (
    GOVERNMENT_SCHEMES,
    HELPLINES,
    SUPPORTED_LANGUAGES,
    build_support_recommendations,
)
from app.ml_models import predictor
from app.telephony import (
    get_twilio_status,
    init_db,
    initiate_outbound_call,
    list_call_logs,
    process_ivr_turn,
    render_twiml_gather,
    render_twiml_greeting,
    update_twilio_call_status,
)

load_dotenv()

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    predictor.ensure_ready()
    init_db()
    yield


app = FastAPI(
    title="Kisan Sahayak — AI Farmer Distress Prediction & Voice Support",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class DistressPredictRequest(BaseModel):
    name: str = "Custom Farmer"
    phone: str = "+919876543210"
    state: str = "Maharashtra"
    district: str = "Yavatmal"
    primary_crop: str = "Cotton"
    preferred_language: str = "hi"
    farm_size_acres: float = Field(default=2.5, ge=0.1, le=200.0)
    irrigation_access: int = Field(default=0, ge=0, le=1)
    has_kcc: int = Field(default=0, ge=0, le=1)
    has_pmfby_insurance: int = Field(default=0, ge=0, le=1)
    scheme_awareness_score: float = Field(default=30.0, ge=0, le=100)
    rainfall_deviation_pct: float = Field(default=-28.0, ge=-90, le=100)
    dry_spell_days: int = Field(default=22, ge=0, le=90)
    heatwave_days: int = Field(default=8, ge=0, le=60)
    soil_moisture_pct: float = Field(default=28.0, ge=0, le=100)
    crop_damage_pct: float = Field(default=42.0, ge=0, le=100)
    price_gap_pct: float = Field(default=-12.0, ge=-80, le=80)
    input_cost_inr: float = Field(default=62000.0, ge=0)
    annual_income_inr: float = Field(default=75000.0, ge=1000)
    debt_inr: float = Field(default=210000.0, ge=0)
    loan_overdue_months: int = Field(default=5, ge=0, le=120)


class ChatRequest(BaseModel):
    message: str
    language: str = "en"
    farmer_id: str | None = None
    farmer_override: dict[str, Any] | None = None
    history: list[dict[str, str]] | None = None


class TTSRequest(BaseModel):
    text: str
    language: str = "en"


class TriggerCallRequest(BaseModel):
    phone_number: str = ""
    farmer_id: str | None = None
    language: str = "en"
    prefer_real_twilio: bool = True
    custom_farmer: dict[str, Any] | None = None


class IVRInputRequest(BaseModel):
    digit: str | None = None
    speech: str | None = None


@app.get("/")
def serve_home():
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        return {"message": "Kisan Sahayak API is running. Static UI not found."}
    return FileResponse(str(index_path))


@app.get("/api/overview")
def get_overview():
    predictor.ensure_ready()
    fdf = predictor.farmers_df
    wdf = predictor.weather_df

    level_counts = fdf["distress_level"].value_counts().to_dict()
    high_risk_count = int(level_counts.get("High", 0) + level_counts.get("Critical", 0))

    district_summary = (
        fdf.groupby(["state", "district"], as_index=False)
        .agg(
            farmer_count=("farmer_id", "count"),
            avg_distress=("distress_score", "mean"),
            high_critical_count=("distress_level", lambda s: int(s.isin(["High", "Critical"]).sum())),
            avg_crop_damage=("crop_damage_pct", "mean"),
        )
        .merge(wdf, on=["state", "district"], how="left")
        .sort_values("avg_distress", ascending=False)
    )

    return {
        "kpis": {
            "total_farmers": int(len(fdf)),
            "high_critical_farmers": high_risk_count,
            "critical_farmers": int(level_counts.get("Critical", 0)),
            "avg_distress_score": round(float(fdf["distress_score"].mean()), 1),
            "uninsured_high_risk": int(
                len(fdf[(fdf["distress_level"].isin(["High", "Critical"])) & (fdf["has_pmfby_insurance"] == 0)])
            ),
            "avg_crop_damage_pct": round(float(fdf["crop_damage_pct"].mean()), 1),
        },
        "distress_distribution": {
            "Low": int(level_counts.get("Low", 0)),
            "Moderate": int(level_counts.get("Moderate", 0)),
            "High": int(level_counts.get("High", 0)),
            "Critical": int(level_counts.get("Critical", 0)),
        },
        "district_summary": district_summary.round(1).to_dict(orient="records"),
        "model_metrics": predictor.metrics,
        "regions": REGIONS,
        "crops": [c["crop"] for c in CROPS],
        "languages": SUPPORTED_LANGUAGES,
        "schemes": GOVERNMENT_SCHEMES,
        "helplines": HELPLINES,
        "twilio_status": get_twilio_status(),
    }


@app.get("/api/farmers")
def list_farmers(
    distress_level: str | None = Query(default=None),
    state: str | None = Query(default=None),
    crop: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=60, ge=1, le=200),
):
    df = predictor.farmers_df.copy()
    if distress_level and distress_level != "All":
        df = df[df["distress_level"] == distress_level]
    if state and state != "All":
        df = df[df["state"] == state]
    if crop and crop != "All":
        df = df[df["primary_crop"] == crop]
    if search:
        q = search.strip().lower()
        df = df[
            df["name"].str.lower().str.contains(q)
            | df["farmer_id"].str.lower().str.contains(q)
            | df["district"].str.lower().str.contains(q)
        ]
    df = df.sort_values("distress_score", ascending=False).head(limit)
    return {"count": int(len(df)), "farmers": df.to_dict(orient="records")}


@app.get("/api/farmers/{farmer_id}")
def get_farmer_detail(farmer_id: str):
    df = predictor.farmers_df
    match = df[df["farmer_id"] == farmer_id]
    if match.empty:
        raise HTTPException(status_code=404, detail="Farmer not found")
    profile = match.iloc[0].to_dict()
    distress = predictor.predict_farmer_distress(profile)
    price_forecast = predictor.predict_crop_price(
        profile["state"], profile["primary_crop"], profile["district"], horizon_months=3
    )
    support = build_support_recommendations(profile, distress, price_forecast)
    return {
        "farmer": profile,
        "distress_prediction": distress,
        "price_forecast": price_forecast,
        "support_plan": support,
    }


@app.post("/api/predict/distress")
def predict_custom_distress(req: DistressPredictRequest):
    payload = req.model_dump()
    payload["debt_to_income_ratio"] = round(req.debt_inr / max(req.annual_income_inr, 15000.0), 2)
    distress = predictor.predict_farmer_distress(payload)
    price_forecast = predictor.predict_crop_price(req.state, req.primary_crop, req.district, horizon_months=3)
    support = build_support_recommendations(payload, distress, price_forecast)
    return {
        "farmer": payload,
        "distress_prediction": distress,
        "price_forecast": price_forecast,
        "support_plan": support,
    }


@app.get("/api/prices/predict")
def predict_prices(
    state: str = Query(default="Maharashtra"),
    crop: str = Query(default="Cotton"),
    district: str | None = Query(default=None),
    horizon_months: int = Query(default=3, ge=1, le=6),
):
    return predictor.predict_crop_price(state=state, crop=crop, district=district, horizon_months=horizon_months)


@app.post("/api/chat")
def chat_endpoint(req: ChatRequest):
    return chatbot.reply(
        message=req.message,
        language=req.language,
        farmer_id=req.farmer_id,
        farmer_override=req.farmer_override,
        history=req.history,
    )


@app.post("/api/tts")
def text_to_speech(req: TTSRequest):
    """Synthesize spoken MP3 audio using gTTS; returns 204 if offline so UI uses Web Speech fallback."""
    text = req.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Text is required")
    lang_meta = SUPPORTED_LANGUAGES.get(req.language, SUPPORTED_LANGUAGES["en"])
    try:
        buf = io.BytesIO()
        tts = gTTS(text=text[:700], lang=lang_meta["tts_code"], slow=False)
        tts.write_to_fp(buf)
        buf.seek(0)
        return StreamingResponse(buf, media_type="audio/mpeg")
    except Exception:
        return Response(status_code=204)


@app.get("/api/call/status")
def call_system_status():
    return get_twilio_status()


@app.post("/api/call/trigger")
def trigger_call(req: TriggerCallRequest):
    return initiate_outbound_call(
        phone_number=req.phone_number,
        farmer_id=req.farmer_id,
        language=req.language,
        prefer_real_twilio=req.prefer_real_twilio,
        custom_farmer=req.custom_farmer,
    )


@app.post("/api/call/{call_id}/ivr")
def simulator_ivr_input(call_id: str, req: IVRInputRequest):
    res = process_ivr_turn(call_id=call_id, digit=req.digit, speech=req.speech)
    if "error" in res:
        raise HTTPException(status_code=404, detail=res["error"])
    return res


@app.get("/api/call/logs")
def get_call_logs(limit: int = Query(default=25, ge=1, le=100)):
    return {"logs": list_call_logs(limit=limit)}


# --- Real Twilio Webhooks (TwiML) ---
@app.post("/api/twilio/voice")
def twilio_voice_webhook(
    call_id: str = Query(...),
    farmer_id: str | None = Query(default=None),
    lang: str = Query(default="en"),
):
    xml = render_twiml_greeting(call_id=call_id, farmer_id=farmer_id, language=lang)
    return Response(content=xml, media_type="application/xml")


@app.post("/api/twilio/gather")
def twilio_gather_webhook(
    call_id: str = Query(...),
    lang: str = Query(default="en"),
    Digits: str | None = Form(default=None),
    SpeechResult: str | None = Form(default=None),
):
    xml = render_twiml_gather(call_id=call_id, digit=Digits, speech=SpeechResult, language=lang)
    return Response(content=xml, media_type="application/xml")


@app.post("/api/twilio/status")
def twilio_status_webhook(
    call_id: str = Query(...),
    CallStatus: str = Form(default="completed"),
):
    update_twilio_call_status(call_id=call_id, call_status=CallStatus)
    return {"ok": True}
