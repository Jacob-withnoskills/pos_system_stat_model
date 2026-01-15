import json
import joblib
import pandas as pd
from pathlib import Path

MODEL_PATH = Path("models/ml_residual_model.pkl")
SEASONAL_PATH = Path("models/seasonal_model.json")

TARGET_DAYS = 30


def run_hybrid_forecast(df: pd.DataFrame):
    """
    df must contain:
    item_name, qty, profit, closing_stock, w_rate, date
    """

    # -------------------------------
    # LOAD MODELS
    # -------------------------------
    ml_model = joblib.load(MODEL_PATH)

    with open(SEASONAL_PATH) as f:
        seasonal = json.load(f)

    # -------------------------------
    # PREP DATA
    # -------------------------------
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["date"])

    days = (df["date"].max() - df["date"].min()).days + 1
    days = max(days, 1)

    # -------------------------------
    # BASELINE FORECAST
    # -------------------------------
    item_summary = (
        df.groupby("item_name")
        .agg(
            total_qty=("qty", "sum"),
            total_profit=("profit", "sum"),
            closing_stock=("closing_stock", "last"),
            w_rate=("w_rate", "mean"),
            last_date=("date", "max")
        )
        .reset_index()
    )

    item_summary["daily_avg"] = item_summary["total_qty"] / days
    item_summary["base_30d"] = item_summary["daily_avg"] * TARGET_DAYS

    # -------------------------------
    # SEASONAL ADJUSTMENT
    # -------------------------------
    item_summary["month"] = item_summary["last_date"].dt.month.astype(str)
    item_summary["seasonal_factor"] = item_summary["month"].map(
        seasonal.get("month_multiplier", {})
    ).fillna(1.0)

    item_summary["seasonal_forecast"] = (
        item_summary["base_30d"] * item_summary["seasonal_factor"]
    )

    # -------------------------------
    # ML RESIDUAL CORRECTION
    # -------------------------------
    item_summary["lag_7"] = item_summary["daily_avg"]
    item_summary["lag_14"] = item_summary["daily_avg"]

    ml_X = item_summary[["lag_7", "lag_14"]]
    ml_adjustment = ml_model.predict(ml_X)

    # -------------------------------
    # HYBRID FORECAST
    # -------------------------------
    item_summary["final_30d_qty"] = (
        item_summary["seasonal_forecast"] * 0.7 +
        ml_adjustment * 0.3
    ).clip(lower=0).round()

    # -------------------------------
    # PURCHASE PLAN
    # -------------------------------
    item_summary["demand_qty"] = (
        item_summary["final_30d_qty"] - item_summary["closing_stock"]
    ).clip(lower=0).round()

    item_summary["value"] = (
        item_summary["demand_qty"] * item_summary["w_rate"]
    ).round(2)

    # -------------------------------
    # PROFIT FORECAST
    # -------------------------------
    item_summary["profit_per_unit"] = (
        item_summary["total_profit"] /
        item_summary["total_qty"].replace(0, 1)
    )

    expected_profit = (
        item_summary["final_30d_qty"] *
        item_summary["profit_per_unit"]
    ).sum()

    # -------------------------------
    # ACTIONS
    # -------------------------------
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

    # -------------------------------
    # PURCHASE OUTPUT
    # -------------------------------
    purchase = dict(
        zip(
            top_demand["item_name"],
            top_demand["demand_qty"].astype(int)
        )
    )

    return {
        "actions": actions,
        "purchase_recommendation": purchase,
        "forecast_30d": {
            "labels": item_summary["item_name"].tolist(),
            "values": item_summary["final_30d_qty"].tolist()
        }
    }
