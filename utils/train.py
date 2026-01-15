import pandas as pd
import joblib
from sklearn.ensemble import RandomForestRegressor
from pathlib import Path

MODEL_PATH = Path("models/ml_residual_model.pkl")

def retrain_model(train_file):
    df = pd.read_csv(train_file)

    # -------------------------------
    # NORMALIZE COLUMNS
    # -------------------------------
    df.columns = df.columns.str.strip().str.lower()

    df.rename(columns={
        "item_name": "item",
        "qty": "qty",
        "date": "date"
    }, inplace=True)

    # -------------------------------
    # DATE HANDLING
    # -------------------------------
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["date"])

    df = df.sort_values(["item", "date"])

    # -------------------------------
    # FEATURE ENGINEERING
    # -------------------------------
    df["lag_7"] = df.groupby("item")["qty"].shift(7)
    df["lag_14"] = df.groupby("item")["qty"].shift(14)

    df["dow"] = df["date"].dt.weekday
    df["month"] = df["date"].dt.month

    df = df.dropna()

    X = df[["lag_7", "lag_14", "dow", "month"]]
    y = df["qty"]

    # -------------------------------
    # MODEL
    # -------------------------------
    model = RandomForestRegressor(
        n_estimators=150,
        max_depth=12,
        min_samples_leaf=5,
        random_state=42,
        n_jobs=-1
    )

    model.fit(X, y)

    MODEL_PATH.parent.mkdir(exist_ok=True)
    joblib.dump(model, MODEL_PATH)

    print("✅ Model retrained successfully")
