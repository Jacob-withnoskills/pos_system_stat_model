import pickle
import joblib
import pandas as pd
from pathlib import Path
from datetime import datetime

# ===============================
# PATHS
# ===============================
MODEL_PATH = Path("models/ml_residual_model.pkl")
SEASONALITY_PATH = Path("models/item_seasonality.pkl")

TARGET_DAYS = 30


def run_hybrid_forecast(df: pd.DataFrame):
    """
    df must contain:
    item_name, qty, profit, closing_stock, w_rate, date
    """

    # ===============================
    # LOAD MODELS (SAFE)
    # ===============================
    try:
        ml_model = joblib.load(MODEL_PATH)
    except Exception as e:
        print("ML model load failed:", e)
        ml_model = None

    try:
        with open(SEASONALITY_PATH, "rb") as f:
            ITEM_SEASONALITY = pickle.load(f)
    except Exception as e:
        print("Seasonality model load failed:", e)
        ITEM_SEASONALITY = {}

    # ===============================
    # PREP DATA
    # ===============================
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["date"])

    if df.empty:
        return {
            "actions": {},
            "forecast_30d": {"labels": [], "values": []},
            "purchase_table": []
        }

    days = max((df["date"].max() - df["date"].min()).days + 1, 1)
    current_month = datetime.now().month

    # ===============================
    # BASELINE AGGREGATION
    # ===============================
    item_summary = (
        df.groupby("item_name", as_index=False)
        .agg(
            total_qty=("qty", "sum"),
            total_profit=("profit", "sum"),
            closing_stock=("closing_stock", "last"),
            w_rate=("w_rate", "mean"),
            last_date=("date", "max")
        )
    )

    item_summary["daily_avg"] = item_summary["total_qty"] / days
    item_summary["base_30d"] = item_summary["daily_avg"] * TARGET_DAYS

    # ===============================
    # SEASONAL ADJUSTMENT (ITEM LEVEL)
    # ===============================
    def seasonal_factor(item_name: str):
        data = ITEM_SEASONALITY.get(item_name)
        if not data:
            return 1.0
        return float(data.get("seasonal_index", {}).get(str(current_month), 1.0))

    item_summary["seasonal_factor"] = item_summary["item_name"].apply(seasonal_factor)
    item_summary["seasonal_forecast"] = (
        item_summary["base_30d"] * item_summary["seasonal_factor"]
    )

    # ===============================
    # ML FEATURE ENGINEERING (MATCH TRAINING)
    # ===============================
    item_summary["lag_1"] = item_summary["daily_avg"]
    item_summary["rolling_7"] = item_summary["daily_avg"]
    item_summary["weekday"] = item_summary["last_date"].dt.weekday
    item_summary["is_weekend"] = (item_summary["weekday"] >= 5).astype(int)
    item_summary["month"] = item_summary["last_date"].dt.month

    ml_features = ["lag_1", "rolling_7", "weekday", "is_weekend", "month"]

    # ===============================
    # ML RESIDUAL CORRECTION (AUTO-SAFE)
    # ===============================
    ml_adjustment = item_summary["seasonal_forecast"]

    if ml_model is not None:
        try:
            # Create all possible lag features
            item_summary["lag_1"] = item_summary["daily_avg"]
            item_summary["lag_7"] = item_summary["daily_avg"]
            item_summary["rolling_7"] = item_summary["daily_avg"]
            item_summary["weekday"] = item_summary["last_date"].dt.weekday
            item_summary["is_weekend"] = (item_summary["weekday"] >= 5).astype(int)
            item_summary["month"] = item_summary["last_date"].dt.month

            # Get exact feature names expected by model
            expected_features = ml_model.feature_names_in_

            ml_X = item_summary[expected_features]
            ml_adjustment = ml_model.predict(ml_X)

        except Exception as e:
            print("ML prediction failed, using seasonal only:", e)

    # ===============================
    # HYBRID FORECAST (FINAL)
    # ===============================
    item_summary["final_30d_qty"] = (
        item_summary["seasonal_forecast"] * 0.7 +
        ml_adjustment * 0.3
    ).clip(lower=0).round().astype(int)

    # ===============================
    # PURCHASE PLAN
    # ===============================
    item_summary["demand_qty"] = (
        item_summary["final_30d_qty"] - item_summary["closing_stock"]
    ).clip(lower=0).astype(int)

    item_summary["value"] = (
        item_summary["demand_qty"] * item_summary["w_rate"]
    ).round(2)

    # ===============================
    # PROFIT FORECAST
    # ===============================
    item_summary["profit_per_unit"] = (
        item_summary["total_profit"] /
        item_summary["total_qty"].replace(0, 1)
    )

    expected_profit = (
        item_summary["final_30d_qty"] *
        item_summary["profit_per_unit"]
    ).sum()

    # ===============================
    # ACTIONS
    # ===============================
    top_demand = item_summary.sort_values(
        "demand_qty", ascending=False
    ).head(3)

    actions = {
        "immediate": (
            f"Order {int(top_demand.iloc[0].demand_qty)} units of "
            f"{top_demand.iloc[0].item_name}"
            if not top_demand.empty
            else "No immediate stock-out risk"
        ),
        "promote": "Promote high-margin Normal movers",
        "reduce": "Reduce Slow-moving inventory",
        "forecast": f"Expect ₹{expected_profit:,.0f} profit next 30 days"
    }

    # ===============================
    # RETURN PAYLOAD (UI READY)
    # ===============================
    return {
        "actions": actions,
        "forecast_30d": {
            "labels": item_summary["item_name"].tolist(),
            "values": item_summary["final_30d_qty"].tolist()
        },
        "purchase_table": item_summary.sort_values(
            ["demand_qty", "value"], ascending=[False, False]
        ).to_dict("records")
    }
