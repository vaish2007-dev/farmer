"""Synthetic dataset generator for Farmer Survey, Weather, and Crop Price data."""

from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

REGIONS = [
    {"state": "Maharashtra", "district": "Yavatmal", "lang": "mr", "rain_norm": 890, "base_temp": 34.0},
    {"state": "Maharashtra", "district": "Nashik", "lang": "mr", "rain_norm": 760, "base_temp": 31.5},
    {"state": "Madhya Pradesh", "district": "Sehore", "lang": "hi", "rain_norm": 1050, "base_temp": 33.0},
    {"state": "Punjab", "district": "Bathinda", "lang": "pa", "rain_norm": 430, "base_temp": 32.5},
    {"state": "Uttar Pradesh", "district": "Jhansi", "lang": "hi", "rain_norm": 820, "base_temp": 34.5},
    {"state": "Telangana", "district": "Warangal", "lang": "te", "rain_norm": 940, "base_temp": 33.5},
    {"state": "Karnataka", "district": "Kalaburagi", "lang": "kn", "rain_norm": 720, "base_temp": 34.0},
    {"state": "Tamil Nadu", "district": "Thanjavur", "lang": "ta", "rain_norm": 980, "base_temp": 32.0},
    {"state": "West Bengal", "district": "Bankura", "lang": "bn", "rain_norm": 1320, "base_temp": 31.0},
    {"state": "Rajasthan", "district": "Barmer", "lang": "hi", "rain_norm": 280, "base_temp": 37.0},
]

CROPS = [
    {"crop": "Cotton", "msp": 7121, "base_price": 6850, "volatility": 0.16, "water_need": "Medium"},
    {"crop": "Soybean", "msp": 4892, "base_price": 4550, "volatility": 0.14, "water_need": "Medium"},
    {"crop": "Paddy (Rice)", "msp": 2300, "base_price": 2250, "volatility": 0.08, "water_need": "High"},
    {"crop": "Wheat", "msp": 2275, "base_price": 2340, "volatility": 0.07, "water_need": "Medium"},
    {"crop": "Onion", "msp": 0, "base_price": 2100, "volatility": 0.34, "water_need": "Medium"},
    {"crop": "Tur (Arhar)", "msp": 7550, "base_price": 7900, "volatility": 0.15, "water_need": "Low"},
    {"crop": "Maize", "msp": 2225, "base_price": 2120, "volatility": 0.11, "water_need": "Medium"},
    {"crop": "Sugarcane", "msp": 340, "base_price": 345, "volatility": 0.05, "water_need": "High"},
    {"crop": "Tomato", "msp": 0, "base_price": 1850, "volatility": 0.38, "water_need": "High"},
    {"crop": "Groundnut", "msp": 6783, "base_price": 6400, "volatility": 0.13, "water_need": "Low"},
]

FIRST_NAMES = [
    "Ramesh", "Suresh", "Mahesh", "Kavita", "Sunita", "Rajesh", "Anil", "Vijay",
    "Lakshmi", "Prakash", "Ganesh", "Meena", "Deepak", "Harish", "rekha", "Sanjay",
    "Manoj", "Savita", "Balwinder", "Kiran", "Venkatesh", "Murugan", "Subhash", "Anita",
]
LAST_NAMES = [
    "Patil", "Deshmukh", "Verma", "Sharma", "Gill", "Reddy", "Gowda", "Nair",
    "Das", "Yadav", "Choudhary", "Kulkarni", "Rao", "Singh", "Joshi", "Pawar",
]


def generate_datasets(seed: int = 42, n_farmers: int = 600) -> dict[str, pd.DataFrame]:
    """Generate weather, crop_prices, and farmers datasets and save to data/."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)

    # 1. Weather dataset by district + current season
    weather_rows = []
    for reg in REGIONS:
        dev_pct = float(np.clip(rng.normal(-14.0, 22.0), -62.0, 68.0))
        actual_rain = round(reg["rain_norm"] * (1.0 + dev_pct / 100.0), 1)
        dry_spell = int(np.clip(round(12 - dev_pct * 0.35 + rng.normal(0, 4)), 2, 45))
        heatwave = int(np.clip(round((reg["base_temp"] - 30.0) * 2.2 + rng.normal(0, 3)), 0, 25))
        flood_risk = round(float(np.clip((dev_pct - 15.0) / 55.0 + rng.uniform(0, 0.2), 0.0, 1.0)), 2)
        soil_moisture = round(float(np.clip(48.0 + dev_pct * 0.45 - heatwave * 0.8 + rng.normal(0, 4), 10.0, 92.0)), 1)
        weather_rows.append(
            {
                "state": reg["state"],
                "district": reg["district"],
                "normal_rainfall_mm": reg["rain_norm"],
                "actual_rainfall_mm": actual_rain,
                "rainfall_deviation_pct": round(dev_pct, 1),
                "dry_spell_days": dry_spell,
                "heatwave_days": heatwave,
                "flood_risk_index": flood_risk,
                "soil_moisture_pct": soil_moisture,
                "avg_temp_c": round(reg["base_temp"] + float(rng.normal(0.5, 1.2)), 1),
            }
        )
    weather_df = pd.DataFrame(weather_rows)

    # 2. Crop price time-series dataset (24 months per crop-state pair) for ML price forecasting
    price_rows = []
    months = pd.date_range("2025-01-01", periods=24, freq="MS")
    for reg in REGIONS:
        for crop_info in CROPS:
            seasonal_amp = crop_info["base_price"] * crop_info["volatility"]
            trend_slope = float(rng.normal(0.002, 0.008))
            for idx, dt in enumerate(months):
                season_wave = np.sin((dt.month / 12.0) * 2 * np.pi + idx * 0.1) * seasonal_amp * 0.65
                weather_shock = (
                    abs(weather_df.loc[weather_df["district"] == reg["district"], "rainfall_deviation_pct"].iloc[0])
                    / 100.0
                    * crop_info["base_price"]
                    * 0.15
                )
                noise = float(rng.normal(0, crop_info["base_price"] * crop_info["volatility"] * 0.35))
                price = max(
                    220.0,
                    crop_info["base_price"] * (1 + trend_slope * idx) + season_wave - weather_shock * 0.3 + noise,
                )
                arrival_tons = max(
                    40.0,
                    round(float(rng.normal(850, 240)) * (1.0 + 0.25 * np.cos((dt.month / 12.0) * 2 * np.pi)), 1),
                )
                price_rows.append(
                    {
                        "date": dt.strftime("%Y-%m-%d"),
                        "month": dt.month,
                        "year": dt.year,
                        "state": reg["state"],
                        "district": reg["district"],
                        "crop": crop_info["crop"],
                        "msp_inr_quintal": crop_info["msp"],
                        "mandi_price_inr_quintal": round(price, 2),
                        "arrival_volume_tons": arrival_tons,
                        "rainfall_deviation_pct": float(
                            weather_df.loc[weather_df["district"] == reg["district"], "rainfall_deviation_pct"].iloc[0]
                        ),
                    }
                )
    prices_df = pd.DataFrame(price_rows)

    # Latest crop prices summary per district + crop
    latest_prices = prices_df.sort_values("date").groupby(["district", "crop"], as_index=False).tail(1)
    prev_prices = prices_df.sort_values("date").groupby(["district", "crop"], as_index=False).nth(-2)

    # 3. Farmer survey dataset
    farmer_rows = []
    for i in range(1, n_farmers + 1):
        reg = REGIONS[int(rng.integers(0, len(REGIONS)))]
        crop_info = CROPS[int(rng.integers(0, len(CROPS)))]
        w_row = weather_df[weather_df["district"] == reg["district"]].iloc[0]

        farm_size = round(float(np.clip(rng.lognormal(0.75, 0.65), 0.5, 18.0)), 2)
        irrigation = int(rng.random() < (0.68 if reg["state"] in ("Punjab", "Tamil Nadu") else 0.44))
        has_kcc = int(rng.random() < 0.48)
        has_pmfby = int(rng.random() < 0.42)
        scheme_awareness = int(np.clip(round(rng.normal(48 if has_kcc else 32, 18)), 5, 98))

        # Local weather + individual vulnerability
        local_rain_dev = round(float(np.clip(w_row["rainfall_deviation_pct"] + rng.normal(0, 8), -75, 75)), 1)
        dry_spell = int(np.clip(w_row["dry_spell_days"] + rng.integers(-4, 6), 0, 50))

        # Crop damage driven by weather extremes + lack of irrigation
        weather_stress = max(0.0, (-local_rain_dev - 10.0) * 0.7) + max(0.0, (local_rain_dev - 22.0) * 0.6)
        irrigation_buffer = 0.55 if irrigation else 1.0
        crop_damage_pct = round(
            float(np.clip((weather_stress * irrigation_buffer) + rng.normal(12, 11), 0.0, 92.0)),
            1,
        )

        # Price realization vs expected / MSP
        lp_match = latest_prices[
            (latest_prices["district"] == reg["district"]) & (latest_prices["crop"] == crop_info["crop"])
        ]
        mandi_price = float(lp_match["mandi_price_inr_quintal"].iloc[0]) if not lp_match.empty else crop_info["base_price"]
        msp = float(crop_info["msp"])
        price_gap_pct = (
            round(((mandi_price - msp) / msp) * 100.0, 1)
            if msp > 0
            else round(float(rng.normal(-6.0, 16.0)), 1)
        )

        # Financial stress variables
        input_cost = round(farm_size * float(rng.uniform(16000, 32000)), -2)
        expected_revenue = max(25000.0, farm_size * float(rng.uniform(32000, 56000)) * (1.0 - crop_damage_pct / 115.0))
        annual_income = round(max(18000.0, expected_revenue - input_cost * 0.55 + float(rng.normal(12000, 15000))), -2)
        debt_inr = round(float(np.clip(rng.lognormal(11.3, 0.75), 10000, 650000)), -2)
        debt_to_income = round(debt_inr / max(annual_income, 15000.0), 2)
        loan_overdue_months = int(np.clip(round(debt_to_income * 2.2 + crop_damage_pct * 0.06 + rng.normal(-1.5, 2.0)), 0, 24))

        # Ground-truth underlying distress score (0-100) + realistic noise
        raw_score = (
            min(26.0, crop_damage_pct * 0.34)
            + min(24.0, debt_to_income * 7.2)
            + min(14.0, loan_overdue_months * 0.95)
            + min(16.0, abs(local_rain_dev) * 0.25)
            + min(10.0, max(0.0, -price_gap_pct) * 0.45)
            + (7.0 if not irrigation else 0.0)
            + (6.0 if not has_pmfby else 0.0)
            + (5.0 if scheme_awareness < 35 else 0.0)
            + float(rng.normal(0, 3.2))
        )
        distress_score = round(float(np.clip(raw_score, 4.0, 98.0)), 1)
        if distress_score >= 72:
            distress_level = "Critical"
        elif distress_score >= 52:
            distress_level = "High"
        elif distress_score >= 32:
            distress_level = "Moderate"
        else:
            distress_level = "Low"

        fname = FIRST_NAMES[int(rng.integers(0, len(FIRST_NAMES)))].capitalize()
        lname = LAST_NAMES[int(rng.integers(0, len(LAST_NAMES)))]
        phone = f"+91{rng.integers(70000, 99999)}{rng.integers(10000, 99999)}"

        farmer_rows.append(
            {
                "farmer_id": f"FRM-{i:04d}",
                "name": f"{fname} {lname}",
                "phone": phone,
                "state": reg["state"],
                "district": reg["district"],
                "preferred_language": reg["lang"],
                "primary_crop": crop_info["crop"],
                "farm_size_acres": farm_size,
                "irrigation_access": irrigation,
                "has_kcc": has_kcc,
                "has_pmfby_insurance": has_pmfby,
                "scheme_awareness_score": scheme_awareness,
                "rainfall_deviation_pct": local_rain_dev,
                "dry_spell_days": dry_spell,
                "heatwave_days": int(w_row["heatwave_days"]),
                "soil_moisture_pct": float(w_row["soil_moisture_pct"]),
                "crop_damage_pct": crop_damage_pct,
                "mandi_price_inr": round(mandi_price, 1),
                "msp_inr": msp,
                "price_gap_pct": price_gap_pct,
                "input_cost_inr": input_cost,
                "annual_income_inr": annual_income,
                "debt_inr": debt_inr,
                "debt_to_income_ratio": debt_to_income,
                "loan_overdue_months": loan_overdue_months,
                "distress_score": distress_score,
                "distress_level": distress_level,
            }
        )

    farmers_df = pd.DataFrame(farmer_rows)

    weather_df.to_csv(DATA_DIR / "weather.csv", index=False)
    prices_df.to_csv(DATA_DIR / "crop_prices.csv", index=False)
    farmers_df.to_csv(DATA_DIR / "farmers.csv", index=False)
    return {"weather": weather_df, "prices": prices_df, "farmers": farmers_df}


if __name__ == "__main__":
    dfs = generate_datasets()
    for name, df in dfs.items():
        print(f"Generated {name}: {len(df)} rows")
