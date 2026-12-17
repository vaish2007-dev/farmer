"""End-to-end tests for data generation, ML models, chatbot, telephony/TwiML, and FastAPI endpoints."""

from fastapi.testclient import TestClient

from app.main import app

def test_full_system_flow():
    with TestClient(app) as client:
        # 1. Overview & ML metrics
        ov_res = client.get("/api/overview")
        assert ov_res.status_code == 200
        ov = ov_res.json()
        assert ov["kpis"]["total_farmers"] == 600
        assert ov["model_metrics"]["distress_level_accuracy"] >= 0.70
        assert ov["model_metrics"]["price_r2"] >= 0.50

        # 2. List farmers and fetch detail + support plan
        farmers_res = client.get("/api/farmers?limit=10")
        assert farmers_res.status_code == 200
        farmers = farmers_res.json()["farmers"]
        assert len(farmers) == 10
        first_id = farmers[0]["farmer_id"]

        detail_res = client.get(f"/api/farmers/{first_id}")
        assert detail_res.status_code == 200
        detail = detail_res.json()
        assert "distress_score" in detail["distress_prediction"]
        assert len(detail["support_plan"]["helplines"]) >= 5

        # 3. Custom distress prediction (high risk scenario)
        custom_res = client.post(
            "/api/predict/distress",
            json={
                "name": "Test Farmer",
                "phone": "+919876543210",
                "state": "Maharashtra",
                "district": "Yavatmal",
                "primary_crop": "Cotton",
                "crop_damage_pct": 65,
                "rainfall_deviation_pct": -40,
                "dry_spell_days": 30,
                "annual_income_inr": 50000,
                "debt_inr": 280000,
                "loan_overdue_months": 9,
                "has_pmfby_insurance": 0,
                "has_kcc": 0,
                "irrigation_access": 0,
            },
        )
        assert custom_res.status_code == 200
        custom_data = custom_res.json()
        assert custom_data["distress_prediction"]["distress_score"] >= 60
        assert custom_data["distress_prediction"]["distress_level"] in ("High", "Critical")
        assert custom_data["support_plan"]["recommended_proactive_call"] is True

        # 4. Crop price prediction
        price_res = client.get("/api/prices/predict?state=Maharashtra&crop=Cotton&horizon_months=3")
        assert price_res.status_code == 200
        price_data = price_res.json()
        assert len(price_data["forecasts"]) == 3

        # 5. Voice-assist chatbot (standard + phone call intent)
        chat_res = client.post(
            "/api/chat",
            json={"message": "Predict my crop price", "language": "en", "farmer_id": first_id},
        )
        assert chat_res.status_code == 200
        assert "mandi rate" in chat_res.json()["reply_en"].lower()

        call_chat_res = client.post(
            "/api/chat",
            json={"message": "Call me on my phone now", "language": "en", "farmer_id": first_id},
        )
        assert call_chat_res.status_code == 200
        assert call_chat_res.json()["suggested_action"]["type"] == "initiate_phone_call"

        # 6. Outbound phone call + IVR turn + TwiML XML
        call_res = client.post(
            "/api/call/trigger",
            json={"phone_number": "+919876543210", "farmer_id": first_id, "language": "en", "prefer_real_twilio": False},
        )
        assert call_res.status_code == 200
        call_id = call_res.json()["call_id"]
        assert call_res.json()["mode"] == "simulator"

        ivr_res = client.post(f"/api/call/{call_id}/ivr", json={"digit": "1"})
        assert ivr_res.status_code == 200
        assert "14447" in ivr_res.json()["spoken_text"]

        twiml_voice = client.post(f"/api/twilio/voice?call_id={call_id}&farmer_id={first_id}&lang=en")
        assert twiml_voice.status_code == 200
        assert "<Response>" in twiml_voice.text and "<Gather" in twiml_voice.text

        twiml_gather = client.post(
            f"/api/twilio/gather?call_id={call_id}&lang=en",
            data={"Digits": "9"},
        )
        assert twiml_gather.status_code == 200
        assert "14416" in twiml_gather.text and "<Hangup" in twiml_gather.text

        logs_res = client.get("/api/call/logs")
        assert logs_res.status_code == 200
        assert any(l["call_id"] == call_id for l in logs_res.json()["logs"])

        # 7. Custom farmer outbound call preserves custom profile across IVR turns
        custom_call_res = client.post(
            "/api/call/trigger",
            json={
                "phone_number": "+919876543210",
                "language": "en",
                "prefer_real_twilio": False,
                "custom_farmer": custom_data["farmer"],
            },
        )
        assert custom_call_res.status_code == 200
        custom_call_id = custom_call_res.json()["call_id"]
        custom_ivr = client.post(f"/api/call/{custom_call_id}/ivr", json={"digit": "1"})
        assert custom_ivr.status_code == 200
        assert "65 percent" in custom_ivr.json()["spoken_text"]
if __name__ == "__main__":
    app.run(debug=True)