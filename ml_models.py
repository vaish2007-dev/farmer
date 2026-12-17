"""ML prediction models for farmer distress risk and crop price forecasting."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingRegressor, RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import accuracy_score, f1_score, mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.data_generator import CROPS, DATA_DIR, generate_datasets

MODEL_DIR = Path(__file__).resolve().parent.parent / "models"

DISTRESS_NUMERIC_FEATURES = [
    "farm_size_acres",
    "irrigation_access",
    "has_kcc",
    "has_pmfby_insurance",
    "scheme_awareness_score",
    "rainfall_deviation_pct",
    "dry_spell_days",
    "heatwave_days",
    "soil_moisture_pct",
    "crop_damage_pct",
    "price_gap_pct",
    "input_cost_inr",
    "annual_income_inr",
    "debt_inr",
    "debt_to_income_ratio",
    "loan_overdue_months",
]
DISTRESS_CATEGORICAL_FEATURES = ["state", "primary_crop"]


def score_to_level(score: float) -> str:
    if score >= 72:
        return "Critical"
    if score >= 52:
        return "High"
    if score >= 32:
        return "Moderate"
    return "Low"


class DistressAndPricePredictor:
    """Loads or trains both Farmer Distress and Crop Price prediction models."""

    def __init__(self) -> None:
        self.distress_reg: Pipeline | None = None
        self.distress_clf: Pipeline | None = None
        self.price_reg: Pipeline | None = None
        self.metrics: dict[str, Any] = {}
        self._farmers_df: pd.DataFrame | None = None
        self._weather_df: pd.DataFrame | None = None
        self._prices_df: pd.DataFrame | None = None

    def ensure_ready(self, force_retrain: bool = False) -> None:
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        if not (DATA_DIR / "farmers.csv").exists() or not (DATA_DIR / "crop_prices.csv").exists():
            generate_datasets()

        self._farmers_df = pd.read_csv(DATA_DIR / "farmers.csv")
        self._weather_df = pd.read_csv(DATA_DIR / "weather.csv")
        self._prices_df = pd.read_csv(DATA_DIR / "crop_prices.csv")

        bundle_path = MODEL_DIR / "models_bundle.joblib"
        if bundle_path.exists() and not force_retrain:
            bundle = joblib.load(bundle_path)
            self.distress_reg = bundle["distress_reg"]
            self.distress_clf = bundle["distress_clf"]
            self.price_reg = bundle["price_reg"]
            self.metrics = bundle["metrics"]
            return

        self.train_all()

    def train_all(self) -> dict[str, Any]:
        if self._farmers_df is None or self._prices_df is None:
            self.ensure_ready(force_retrain=False)

        assert self._farmers_df is not None
        assert self._prices_df is not None

        # --- 1. Farmer Distress Models ---
        df = self._farmers_df.copy()
        X = df[DISTRESS_NUMERIC_FEATURES + DISTRESS_CATEGORICAL_FEATURES]
        y_score = df["distress_score"]
        y_level = df["distress_level"]

        X_train, X_test, y_s_train, y_s_test, y_l_train, y_l_test = train_test_split(
            X, y_score, y_level, test_size=0.2, random_state=42, stratify=y_level
        )

        preprocessor = ColumnTransformer(
            transformers=[
                ("num", StandardScaler(), DISTRESS_NUMERIC_FEATURES),
                ("cat", OneHotEncoder(handle_unknown="ignore"), DISTRESS_CATEGORICAL_FEATURES),
            ]
        )

        self.distress_reg = Pipeline(
            steps=[
                ("prep", preprocessor),
                ("model", GradientBoostingRegressor(n_estimators=180, max_depth=4, random_state=42)),
            ]
        )
        self.distress_reg.fit(X_train, y_s_train)
        pred_scores = np.clip(self.distress_reg.predict(X_test), 0, 100)

        self.distress_clf = Pipeline(
            steps=[
                ("prep", preprocessor),
                ("model", RandomForestClassifier(n_estimators=200, class_weight="balanced", random_state=42)),
            ]
        )
        self.distress_clf.fit(X_train, y_l_train)
        pred_levels = self.distress_clf.predict(X_test)

        # --- 2. Crop Price Forecasting Model ---
        pdf = self._prices_df.sort_values(["district", "crop", "date"]).copy()
        pdf["lag_1m"] = pdf.groupby(["district", "crop"])["mandi_price_inr_quintal"].shift(1)
        pdf["lag_2m"] = pdf.groupby(["district", "crop"])["mandi_price_inr_quintal"].shift(2)
        pdf["lag_3m"] = pdf.groupby(["district", "crop"])["mandi_price_inr_quintal"].shift(3)
        pdf["rolling_3m"] = (
            pdf.groupby(["district", "crop"])["mandi_price_inr_quintal"]
            .transform(lambda s: s.shift(1).rolling(3).mean())
        )
        pdf_clean = pdf.dropna().copy()

        price_num = [
            "month",
            "msp_inr_quintal",
            "arrival_volume_tons",
            "rainfall_deviation_pct",
            "lag_1m",
            "lag_2m",
            "lag_3m",
            "rolling_3m",
        ]
        price_cat = ["state", "crop"]
        Xp = pdf_clean[price_num + price_cat]
        yp = pdf_clean["mandi_price_inr_quintal"]

        Xp_train, Xp_test, yp_train, yp_test = train_test_split(Xp, yp, test_size=0.2, random_state=42)
        price_prep = ColumnTransformer(
            transformers=[
                ("num", StandardScaler(), price_num),
                ("cat", OneHotEncoder(handle_unknown="ignore"), price_cat),
            ]
        )
        self.price_reg = Pipeline(
            steps=[
                ("prep", price_prep),
                ("model", RandomForestRegressor(n_estimators=160, max_depth=12, random_state=42, n_jobs=-1)),
            ]
        )
        self.price_reg.fit(Xp_train, yp_train)
        pred_prices = self.price_reg.predict(Xp_test)

        self.metrics = {
            "distress_score_mae": round(float(mean_absolute_error(y_s_test, pred_scores)), 2),
            "distress_score_r2": round(float(r2_score(y_s_test, pred_scores)), 3),
            "distress_level_accuracy": round(float(accuracy_score(y_l_test, pred_levels)), 3),
            "distress_level_f1_weighted": round(float(f1_score(y_l_test, pred_levels, average="weighted")), 3),
            "price_mae_inr": round(float(mean_absolute_error(yp_test, pred_prices)), 2),
            "price_r2": round(float(r2_score(yp_test, pred_prices)), 3),
            "training_samples_farmers": int(len(df)),
            "training_samples_prices": int(len(pdf_clean)),
        }

        joblib.dump(
            {
                "distress_reg": self.distress_reg,
                "distress_clf": self.distress_clf,
                "price_reg": self.price_reg,
                "metrics": self.metrics,
            },
            MODEL_DIR / "models_bundle.joblib",
        )
        return self.metrics

    @property
    def farmers_df(self) -> pd.DataFrame:
        if self._farmers_df is None:
            self.ensure_ready()
        assert self._farmers_df is not None
        return self._farmers_df

    @property
    def weather_df(self) -> pd.DataFrame:
        if self._weather_df is None:
            self.ensure_ready()
        assert self._weather_df is not None
        return self._weather_df

    @property
    def prices_df(self) -> pd.DataFrame:
        if self._prices_df is None:
            self.ensure_ready()
        assert self._prices_df is not None
        return self._prices_df

    def predict_farmer_distress(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Predict distress score, level, probabilities, and explainable risk factors."""
        self.ensure_ready()
        assert self.distress_reg is not None and self.distress_clf is not None

        annual_income = max(float(payload.get("annual_income_inr", 80000)), 15000.0)
        debt_inr = float(payload.get("debt_inr", 120000))
        debt_to_income = float(payload.get("debt_to_income_ratio", round(debt_inr / annual_income, 2)))

        row = {
            "farm_size_acres": float(payload.get("farm_size_acres", 2.5)),
            "irrigation_access": int(payload.get("irrigation_access", 0)),
            "has_kcc": int(payload.get("has_kcc", 0)),
            "has_pmfby_insurance": int(payload.get("has_pmfby_insurance", 0)),
            "scheme_awareness_score": float(payload.get("scheme_awareness_score", 35)),
            "rainfall_deviation_pct": float(payload.get("rainfall_deviation_pct", -20.0)),
            "dry_spell_days": int(payload.get("dry_spell_days", 18)),
            "heatwave_days": int(payload.get("heatwave_days", 6)),
            "soil_moisture_pct": float(payload.get("soil_moisture_pct", 34.0)),
            "crop_damage_pct": float(payload.get("crop_damage_pct", 25.0)),
            "price_gap_pct": float(payload.get("price_gap_pct", -8.0)),
            "input_cost_inr": float(payload.get("input_cost_inr", 55000.0)),
            "annual_income_inr": annual_income,
            "debt_inr": debt_inr,
            "debt_to_income_ratio": debt_to_income,
            "loan_overdue_months": int(payload.get("loan_overdue_months", 3)),
            "state": str(payload.get("state", "Maharashtra")),
            "primary_crop": str(payload.get("primary_crop", "Cotton")),
        }
        input_df = pd.DataFrame([row])

        score = float(np.clip(self.distress_reg.predict(input_df)[0], 0.0, 100.0))
        level = score_to_level(score)
        clf_classes = list(self.distress_clf.classes_)
        clf_probs = self.distress_clf.predict_proba(input_df)[0]
        class_probabilities = {cls: round(float(p), 3) for cls, p in zip(clf_classes, clf_probs)}

        factors = self._explain_distress_drivers(row)
        return {
            "distress_score": round(score, 1),
            "distress_level": level,
            "class_probabilities": class_probabilities,
            "top_risk_factors": factors,
            "normalized_input": row,
        }

    @staticmethod
    def _explain_distress_drivers(row: dict[str, Any]) -> list[dict[str, Any]]:
        drivers: list[dict[str, Any]] = []
        if row["crop_damage_pct"] >= 30:
            drivers.append(
                {
                    "category": "Crop Damage",
                    "severity": "High" if row["crop_damage_pct"] >= 50 else "Medium",
                    "detail": f"Reported {row['crop_damage_pct']:.0f}% crop damage requiring urgent insurance/relief.",
                    "impact_points": round(min(26.0, row["crop_damage_pct"] * 0.34), 1),
                }
            )
        if row["debt_to_income_ratio"] >= 1.5 or row["loan_overdue_months"] >= 3:
            drivers.append(
                {
                    "category": "Financial / Debt Stress",
                    "severity": "High" if row["debt_to_income_ratio"] >= 2.5 else "Medium",
                    "detail": (
                        f"Debt-to-income ratio is {row['debt_to_income_ratio']:.2f}x "
                        f"with {row['loan_overdue_months']} months overdue."
                    ),
                    "impact_points": round(min(24.0, row["debt_to_income_ratio"] * 7.2), 1),
                }
            )
        if row["rainfall_deviation_pct"] <= -20 or row["rainfall_deviation_pct"] >= 25 or row["dry_spell_days"] >= 20:
            rain_desc = "deficit" if row["rainfall_deviation_pct"] < 0 else "excess"
            drivers.append(
                {
                    "category": "Climate & Irregular Rainfall",
                    "severity": "High" if abs(row["rainfall_deviation_pct"]) >= 30 else "Medium",
                    "detail": (
                        f"Rainfall {rain_desc} of {row['rainfall_deviation_pct']:+.1f}% "
                        f"with {row['dry_spell_days']} dry-spell days."
                    ),
                    "impact_points": round(min(16.0, abs(row["rainfall_deviation_pct"]) * 0.25), 1),
                }
            )
        if row["price_gap_pct"] < -5:
            drivers.append(
                {
                    "category": "Market / Price Risk",
                    "severity": "Medium",
                    "detail": f"Local mandi price is {abs(row['price_gap_pct']):.1f}% below benchmark/MSP.",
                    "impact_points": round(min(10.0, abs(row["price_gap_pct"]) * 0.45), 1),
                }
            )
        if not row["has_pmfby_insurance"]:
            drivers.append(
                {
                    "category": "Uninsured Crop Exposure",
                    "severity": "Medium",
                    "detail": "Not enrolled in PMFBY crop insurance against weather losses.",
                    "impact_points": 6.0,
                }
            )
        if not row["irrigation_access"]:
            drivers.append(
                {
                    "category": "Rainfed Vulnerability",
                    "severity": "Medium",
                    "detail": "No assured irrigation access; highly exposed to monsoon breaks.",
                    "impact_points": 7.0,
                }
            )
        if row["scheme_awareness_score"] < 40:
            drivers.append(
                {
                    "category": "Low Scheme Awareness",
                    "severity": "Low",
                    "detail": f"Scheme awareness score is {row['scheme_awareness_score']:.0f}/100; missing available subsidies.",
                    "impact_points": 5.0,
                }
            )
        drivers.sort(key=lambda d: d["impact_points"], reverse=True)
        return drivers[:5]

    def predict_crop_price(self, state: str, crop: str, district: str | None = None, horizon_months: int = 3) -> dict[str, Any]:
        """Predict future mandi crop prices for 1..horizon_months ahead using the trained ML price regressor."""
        self.ensure_ready()
        assert self.price_reg is not None

        pdf = self.prices_df
        subset = pdf[(pdf["state"] == state) & (pdf["crop"] == crop)]
        if district:
            d_sub = subset[subset["district"] == district]
            if not d_sub.empty:
                subset = d_sub
        if subset.empty:
            subset = pdf[pdf["crop"] == crop]
        if subset.empty:
            subset = pdf

        hist = subset.sort_values("date").tail(6).copy()
        last_row = hist.iloc[-1]
        recent_prices = list(hist["mandi_price_inr_quintal"].astype(float).values)
        while len(recent_prices) < 3:
            recent_prices.insert(0, recent_prices[0])

        msp = float(last_row["msp_inr_quintal"])
        current_price = float(recent_prices[-1])
        last_month = int(last_row["month"])
        arrival_vol = float(last_row["arrival_volume_tons"])
        rain_dev = float(last_row["rainfall_deviation_pct"])

        forecasts = []
        rolling_window = recent_prices[-3:]
        for step in range(1, horizon_months + 1):
            next_month = ((last_month - 1 + step) % 12) + 1
            feat_df = pd.DataFrame(
                [
                    {
                        "month": next_month,
                        "msp_inr_quintal": msp,
                        "arrival_volume_tons": arrival_vol,
                        "rainfall_deviation_pct": rain_dev,
                        "lag_1m": rolling_window[-1],
                        "lag_2m": rolling_window[-2],
                        "lag_3m": rolling_window[-3],
                        "rolling_3m": float(np.mean(rolling_window[-3:])),
                        "state": str(last_row["state"]),
                        "crop": crop,
                    }
                ]
            )
            pred_price = round(float(self.price_reg.predict(feat_df)[0]), 1)
            forecasts.append({"month_ahead": step, "month_number": next_month, "predicted_price_inr": pred_price})
            rolling_window.append(pred_price)
            rolling_window = rolling_window[-3:]

        final_pred = forecasts[-1]["predicted_price_inr"]
        pct_change = round(((final_pred - current_price) / max(current_price, 1.0)) * 100.0, 1)

        if pct_change <= -6.0 or (msp > 0 and final_pred < msp * 0.94):
            outlook = "Price Drop Risk"
            advice = (
                f"Expected {pct_change:+.1f}% change over {horizon_months} months. "
                "Avoid distress selling immediately at farmgate; compare e-NAM mandis or store in accredited warehouses (e-NWR)."
            )
        elif pct_change >= 4.0:
            outlook = "Upward / Favorable"
            advice = (
                f"Prices are projected to rise {pct_change:+.1f}% over {horizon_months} months. "
                "If storage is available, staggered selling may yield better returns."
            )
        else:
            outlook = "Stable"
            advice = (
                f"Prices look relatively steady ({pct_change:+.1f}%). "
                "Track daily e-NAM rates and sell when grade quality fetches MSP or higher."
            )

        crop_meta = next((c for c in CROPS if c["crop"] == crop), {"volatility": 0.15})
        return {
            "state": str(last_row["state"]),
            "district": str(last_row["district"]),
            "crop": crop,
            "current_mandi_price_inr": round(current_price, 1),
            "msp_inr_quintal": msp,
            "forecasts": forecasts,
            "projected_change_pct": pct_change,
            "outlook": outlook,
            "volatility_index": crop_meta["volatility"],
            "market_advice": advice,
            "recent_history": [
                {"date": r["date"], "price": round(float(r["mandi_price_inr_quintal"]), 1)}
                for _, r in hist.iterrows()
            ],
        }


predictor = DistressAndPricePredictor()
