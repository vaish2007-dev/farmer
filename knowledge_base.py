"""Domain knowledge base for farmer schemes, helplines, climate/crop advisories, and personalized recommendations."""

from __future__ import annotations

from typing import Any

SUPPORTED_LANGUAGES: dict[str, dict[str, str]] = {
    "en": {"name": "English", "tts_code": "en", "bcp47": "en-IN", "twilio_voice": "Polly.Aditi"},
    "hi": {"name": "Hindi (हिन्दी)", "tts_code": "hi", "bcp47": "hi-IN", "twilio_voice": "Polly.Aditi"},
    "mr": {"name": "Marathi (मराठी)", "tts_code": "mr", "bcp47": "mr-IN", "twilio_voice": "Polly.Aditi"},
    "pa": {"name": "Punjabi (ਪੰਜਾਬੀ)", "tts_code": "pa", "bcp47": "pa-IN", "twilio_voice": "Polly.Aditi"},
    "te": {"name": "Telugu (తెలుగు)", "tts_code": "te", "bcp47": "te-IN", "twilio_voice": "Polly.Aditi"},
    "ta": {"name": "Tamil (தமிழ்)", "tts_code": "ta", "bcp47": "ta-IN", "twilio_voice": "Polly.Aditi"},
    "kn": {"name": "Kannada (ಕನ್ನಡ)", "tts_code": "kn", "bcp47": "kn-IN", "twilio_voice": "Polly.Aditi"},
    "bn": {"name": "Bengali (বাংলা)", "tts_code": "bn", "bcp47": "bn-IN", "twilio_voice": "Polly.Aditi"},
}

HELPLINES: list[dict[str, str]] = [
    {
        "name": "Kisan Call Centre (KCC)",
        "number": "1800-180-1551",
        "hours": "6:00 AM - 10:00 PM (All 7 days, 22 local languages)",
        "purpose": "Free real-time crop advisory, pest control, weather & scheme guidance from agricultural experts.",
        "category": "Timely Guidance",
    },
    {
        "name": "PMFBY Crop Insurance Helpline (Krishi Rakshak)",
        "number": "14447",
        "hours": "24x7 Toll-Free",
        "purpose": "Report crop damage within 72 hours of hailstorm, flood, or drought and track insurance claims.",
        "category": "Crop Damage",
    },
    {
        "name": "Tele-MANAS Farmer Mental Health & Crisis Support",
        "number": "14416",
        "hours": "24x7 Confidential & Free",
        "purpose": "Immediate psychological counseling and distress support for farmers and families in crisis.",
        "category": "Mental Health & Crisis",
    },
    {
        "name": "PM-KISAN & Direct Benefit Helpline",
        "number": "155261 / 011-24300606",
        "hours": "Mon-Sat (Working Hours)",
        "purpose": "Check PM-KISAN ₹6,000/year installment status, e-KYC, and Aadhaar bank seeding issues.",
        "category": "Financial Support",
    },
    {
        "name": "e-NAM National Mandi Helpline",
        "number": "1800-270-0224",
        "hours": "Mon-Sat 9:00 AM - 6:00 PM",
        "purpose": "Check live mandi prices across India, register for online bidding, and avoid distress sales.",
        "category": "Crop Price & Market",
    },
]

GOVERNMENT_SCHEMES: list[dict[str, Any]] = [
    {
        "id": "pmfby",
        "name": "Pradhan Mantri Fasal Bima Yojana (PMFBY)",
        "problem_area": "Crop Damage & Irregular Rainfall",
        "benefit": "Covers yield loss from drought, flood, hailstorm, and post-harvest damage at just 1.5%–2% farmer premium.",
        "eligibility": "All farmers (loanee and non-loanee) growing notified crops in notified areas.",
        "how_to_apply": "Enroll via bank/CSC or pmfby.gov.in before cut-off; report damage within 72 hours on 14447 or Crop Insurance App.",
        "documents": "Aadhaar, Land Record (7/12 or Khasra), Bank Passbook, Sowing Certificate.",
    },
    {
        "id": "pm_kisan",
        "name": "PM-KISAN Samman Nidhi",
        "problem_area": "Financial Stress & Input Cost",
        "benefit": "₹6,000/year direct bank transfer in 3 equal installments of ₹2,000 to support seeds and fertilizers.",
        "eligibility": "All landholding farmer families (subject to income-tax exclusion criteria).",
        "how_to_apply": "Register at pmkisan.gov.in or local Patwari/CSC and complete Aadhaar e-KYC.",
        "documents": "Aadhaar Card, Land Ownership Papers, Bank Account linked with Aadhaar.",
    },
    {
        "id": "kcc",
        "name": "Kisan Credit Card (KCC) & Interest Subvention",
        "problem_area": "Financial Problem & High-Interest Debt",
        "benefit": "Crop loans up to ₹3 lakh at effective 4% annual interest (with 3% prompt repayment incentive); collateral-free up to ₹1.6 lakh.",
        "eligibility": "Individual/joint cultivators, tenant farmers, sharecroppers, and SHGs.",
        "how_to_apply": "Apply at any regional rural, cooperative, or commercial bank branch or via CSC.",
        "documents": "Aadhaar, PAN/Voter ID, Land record or tenancy proof, 2 passport photos.",
    },
    {
        "id": "pmksy",
        "name": "PM Krishi Sinchayee Yojana (PMKSY - Per Drop More Crop)",
        "problem_area": "Climate Change & Irregular Rainfall",
        "benefit": "45%–55% subsidy on drip and sprinkler micro-irrigation systems to protect crops during dry spells.",
        "eligibility": "Small and marginal farmers prioritized across rainfed and water-stressed districts.",
        "how_to_apply": "Apply through your State Agriculture/Horticulture portal or District Agriculture Officer.",
        "documents": "Aadhaar, Land Record, Bank details, Micro-irrigation vendor quotation.",
    },
    {
        "id": "enam",
        "name": "e-NAM (Electronic National Agriculture Market) & e-NWR",
        "problem_area": "Crop Price Prediction & Distress Selling",
        "benefit": "Transparent multi-mandi online bidding plus 7% interest-subvented pledge loans against stored produce (e-NWR).",
        "eligibility": "Farmers with harvested produce registered at an e-NAM linked mandi.",
        "how_to_apply": "Register free at enam.gov.in or the mandi gate helpdesk before bringing produce.",
        "documents": "Aadhaar, Bank Account Details, Mobile Number.",
    },
    {
        "id": "soil_health",
        "name": "Soil Health Card & Climate-Resilient Seed Advisory",
        "problem_area": "Timely Guidance & Input Optimization",
        "benefit": "Free soil nutrient testing every 2 years reducing fertilizer waste by 15–20% and matching drought/flood tolerant seeds.",
        "eligibility": "All farmers nationwide.",
        "how_to_apply": "Contact nearest Krishi Vigyan Kendra (KVK) or Agriculture Extension Officer.",
        "documents": "Aadhaar and basic plot details.",
    },
    {
        "id": "sdrf",
        "name": "State Disaster Response Fund (SDRF) Input Subsidy",
        "problem_area": "Severe Crop Damage (>33% loss)",
        "benefit": "Immediate per-hectare relief compensation when unseasonal rain, hail, or drought damages >=33% of standing crop.",
        "eligibility": "Farmers in notified disaster-affected blocks, even without crop insurance.",
        "how_to_apply": "Submit crop loss application to local Tehsildar / Patwari / Agriculture Officer during Panchnama survey.",
        "documents": "Aadhaar, Land Record, Bank Passbook, Geo-tagged crop damage photos.",
    },
]


def build_support_recommendations(
    farmer_profile: dict[str, Any],
    distress_result: dict[str, Any],
    price_forecast: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate personalized, prioritized support schemes, advisories, and helplines."""
    score = float(distress_result.get("distress_score", 40))
    level = distress_result.get("distress_level", "Moderate")
    crop_damage = float(farmer_profile.get("crop_damage_pct", 0))
    rain_dev = float(farmer_profile.get("rainfall_deviation_pct", 0))
    dry_spell = int(farmer_profile.get("dry_spell_days", 0))
    irrigation = int(farmer_profile.get("irrigation_access", 0))
    has_kcc = int(farmer_profile.get("has_kcc", 0))
    has_pmfby = int(farmer_profile.get("has_pmfby_insurance", 0))
    dti = float(farmer_profile.get("debt_to_income_ratio", 1.0))
    overdue = int(farmer_profile.get("loan_overdue_months", 0))
    awareness = float(farmer_profile.get("scheme_awareness_score", 50))
    crop = str(farmer_profile.get("primary_crop", "Crop"))

    urgent_actions: list[dict[str, str]] = []
    matched_schemes: list[dict[str, Any]] = []
    advisories: list[dict[str, str]] = []

    # 1. Crop Damage handling
    if crop_damage >= 25:
        if has_pmfby:
            urgent_actions.append(
                {
                    "priority": "Immediate (Within 72 Hours)",
                    "title": "File PMFBY Crop Loss Intimation",
                    "action": (
                        f"Your {crop} damage is {crop_damage:.0f}%. Call 14447 or open the PMFBY Crop Insurance App "
                        "with geo-tagged field photos immediately to lock in your claim."
                    ),
                }
            )
        else:
            urgent_actions.append(
                {
                    "priority": "High Priority",
                    "title": "Apply for SDRF Relief & Enroll in PMFBY Next Season",
                    "action": (
                        f"With {crop_damage:.0f}% crop loss and no PMFBY cover, request a joint Panchnama inspection "
                        "via your local Patwari/Agriculture Officer for SDRF compensation (>=33% loss rule)."
                    ),
                }
            )
        matched_schemes.append(next(s for s in GOVERNMENT_SCHEMES if s["id"] == "pmfby"))
        matched_schemes.append(next(s for s in GOVERNMENT_SCHEMES if s["id"] == "sdrf"))

    # 2. Financial & Debt stress
    if dti >= 1.5 or overdue >= 2 or not has_kcc:
        urgent_actions.append(
            {
                "priority": "High Priority" if dti >= 2.0 else "Recommended",
                "title": "Debt Restructuring & Low-Interest KCC Credit",
                "action": (
                    "Approach your bank branch for RBI crop-loan restructuring (if affected by natural calamity) "
                    "and switch high-interest private loans to Kisan Credit Card (4% effective interest)."
                ),
            }
        )
        matched_schemes.append(next(s for s in GOVERNMENT_SCHEMES if s["id"] == "kcc"))
        matched_schemes.append(next(s for s in GOVERNMENT_SCHEMES if s["id"] == "pm_kisan"))

    # 3. Climate & Irregular Rainfall
    if rain_dev <= -18 or dry_spell >= 16 or not irrigation:
        advisories.append(
            {
                "topic": "Climate & Moisture Stress",
                "guidance": (
                    f"Rainfall deviation is {rain_dev:+.1f}% with {dry_spell} dry-spell days. "
                    "Apply crop residue mulching to conserve soil moisture, avoid top-dressing urea during dry spells, "
                    "and apply for 45–55% PMKSY drip/sprinkler subsidy."
                ),
            }
        )
        matched_schemes.append(next(s for s in GOVERNMENT_SCHEMES if s["id"] == "pmksy"))
    elif rain_dev >= 22:
        advisories.append(
            {
                "topic": "Excess Rainfall & Waterlogging",
                "guidance": (
                    f"Excess rainfall ({rain_dev:+.1f}%) increases root-rot and fungal blight risk. "
                    "Open field drainage channels immediately and spray recommended preventive fungicide per KVK guidance."
                ),
            }
        )

    # 4. Crop Price Prediction
    if price_forecast:
        advisories.append(
            {
                "topic": f"Market & Price Forecast ({crop})",
                "guidance": price_forecast["market_advice"],
            }
        )
        if price_forecast.get("outlook") == "Price Drop Risk":
            matched_schemes.append(next(s for s in GOVERNMENT_SCHEMES if s["id"] == "enam"))

    # 5. Awareness & Timely Guidance
    if awareness < 45 or not matched_schemes:
        matched_schemes.append(next(s for s in GOVERNMENT_SCHEMES if s["id"] == "pm_kisan"))
        matched_schemes.append(next(s for s in GOVERNMENT_SCHEMES if s["id"] == "soil_health"))
    if not has_pmfby and all(s["id"] != "pmfby" for s in matched_schemes):
        matched_schemes.append(next(s for s in GOVERNMENT_SCHEMES if s["id"] == "pmfby"))

    # Deduplicate schemes preserving order
    seen = set()
    unique_schemes = []
    for s in matched_schemes:
        if s["id"] not in seen:
            seen.add(s["id"])
            unique_schemes.append(s)

    # 6. Auto phone call recommendation for High/Critical distress
    recommended_call = score >= 52
    if level == "Critical":
        urgent_actions.insert(
            0,
            {
                "priority": "Critical Alert",
                "title": "Proactive Voice Outreach & Crisis Support",
                "action": (
                    "Distress score is Critical. Trigger an immediate automated bilingual voice check-in call "
                    "and connect with Tele-MANAS (14416) or Kisan Call Centre (1800-180-1551) if needed."
                ),
            },
        )

    return {
        "recommended_proactive_call": recommended_call,
        "urgent_actions": urgent_actions,
        "matched_schemes": unique_schemes,
        "climate_and_market_advisories": advisories,
        "helplines": HELPLINES,
    }
