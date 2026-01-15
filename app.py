import pandas as pd
import os
import sys

# 🔥 CRITICAL FIX: Prevent Flask/Click stdout crash in EXE
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

from flask import Flask, render_template, request, jsonify

app = Flask(__name__)

SESSION_FILE = "data/session_upload.csv"
TRAIN_FILE = "data/training_history.csv"


@app.route("/")
def dashboard():
    return render_template("dashboard.html")


@app.route("/upload", methods=["POST"])
def upload_files():
    files = request.files.getlist("files")
    dfs = []

    # ===============================
    # FILE LOAD
    # ===============================
    for f in files:
        name = f.filename.lower()

        if name.endswith(".csv"):
            df = pd.read_csv(f)
        elif name.endswith(".xlsx"):
            df = pd.read_excel(f, engine="openpyxl")
        elif name.endswith(".xls"):
            try:
                df = pd.read_excel(f, engine="xlrd")
            except:
                f.seek(0)
                df = pd.read_csv(f, sep="\t")
        else:
            return jsonify({"error": "Unsupported file"}), 400

        dfs.append(df)

    sales = pd.concat(dfs, ignore_index=True)

    # ===============================
    # COLUMN NORMALIZATION
    # ===============================
    sales.columns = sales.columns.str.strip().str.lower()

    sales.rename(columns={
        "item_name": "item_name",
        "net_qty": "qty",
        "r_amt": "amount",
        "profit": "profit",
        "closing_stock": "closing_stock",
        "date": "date",
        "w_rate": "w_rate",
        "gp_index_no": "gp_index_no"
    }, inplace=True)

    sales = sales.loc[:, ~sales.columns.duplicated()]

    # ===============================
    # 🔥 FILE TYPE DETECTION (FIXED)
    # ===============================
    IS_LIQUOR_FILE = "gp_index_no" not in sales.columns

    # ===============================
    # DATA CLEANING
    # ===============================
    if "item_name" in sales.columns:
        footer_idx = sales[
            sales["item_name"]
            .astype(str)
            .str.contains(
                "group total|report total|summary|ledger",
                case=False,
                na=False
            )
        ].index
        if len(footer_idx) > 0:
            sales = sales.loc[:footer_idx[0] - 1]

    numeric_cols = [
        "w_rate", "r_rate", "qty", "refund_qty",
        "amount", "w_amt", "profit",
        "o_b", "closing_stock", "net_tax"
    ]

    for col in numeric_cols:
        if col in sales.columns:
            sales[col] = (
                sales[col]
                .astype(str)
                .str.replace(",", "", regex=False)
                .str.replace("'", "", regex=False)
            )
            sales[col] = pd.to_numeric(sales[col], errors="coerce")

    sales = sales[
        (sales["qty"].fillna(0) > 0) &
        (sales["amount"].fillna(0) > 0)
    ]

    if "date" in sales.columns:
        sales["date"] = pd.to_datetime(
            sales["date"], errors="coerce", dayfirst=True
        )

    # ===============================
    # REQUIRED COLUMNS CHECK
    # ===============================
    required = {"item_name", "qty", "amount"}
    missing = required - set(sales.columns)
    if missing:
        return jsonify({
            "error": "Missing required columns",
            "missing": list(missing),
            "available_columns": sales.columns.tolist()
        }), 400

    sales["qty"] = sales["qty"].fillna(0)
    sales["amount"] = sales["amount"].fillna(0)
    sales["profit"] = sales.get("profit", 0).fillna(0)
    sales["closing_stock"] = sales.get("closing_stock", 0).fillna(0)
    sales["w_rate"] = sales.get("w_rate", 0).fillna(0)

    # ===============================
    # CATEGORY LOGIC
    # ===============================
    def derive_category(gp):
        if not isinstance(gp, str):
            return "Unknown"
        gp = gp.upper().strip()
        if gp.startswith("I/"):
            return "Cat-1"
        elif gp.startswith("II/"):
            return "Cat-2"
        elif gp.startswith("III/"):
            return "Cat-3"
        elif gp.startswith("IV/"):
            return "Cat-4"
        elif gp.startswith("V/"):
            return "Cat-5"
        elif gp.startswith("VI/"):
            return "Cat-6"
        return "Unknown"

    if IS_LIQUOR_FILE:
        # 🔴 Liquor categories
        sales["_qty_rank"] = sales.groupby("item_name")["qty"].transform(
            lambda x: x.rank(pct=True)
        )
        sales["category"] = sales["_qty_rank"].apply(
            lambda p: "Top Liquor" if p >= 0.70 else "Liquor"
        )
        sales.drop(columns=["_qty_rank"], inplace=True)
    else:
        # 🟢 Grocery categories
        sales["category"] = sales["gp_index_no"].apply(derive_category)

    # ===============================
    # ITEM SUMMARY
    # ===============================
    item_summary = (
        sales
        .groupby(["category", "item_name"])
        .agg(
            total_qty=("qty", "sum"),
            total_revenue=("amount", "sum"),
            total_profit=("profit", "sum"),
            closing_stock=("closing_stock", "last"),
            w_rate=("w_rate", "mean")
        )
        .reset_index()
    )

    # ===============================
    # FAST / NORMAL / SLOW
    # ===============================
    item_summary["qty_rank_pct"] = item_summary["total_qty"].rank(pct=True)

    def classify(p):
        if p >= 0.70:
            return "Fast"
        elif p >= 0.30:
            return "Normal"
        return "Slow"

    item_summary["movement"] = item_summary["qty_rank_pct"].apply(classify)

    movement_breakdown = (
        item_summary
        .groupby("movement")["total_qty"]
        .sum()
        .reindex(["Fast", "Normal", "Slow"], fill_value=0)
    )

    # ===============================
    # FORECAST & DEMAND
    # ===============================
    if "date" in sales.columns and sales["date"].notna().any():
        days_analysed = (sales["date"].max() - sales["date"].min()).days + 1
    else:
        days_analysed = 1

    TARGET_DAYS = 20

    item_summary["daily_forecast"] = item_summary["total_qty"] / max(days_analysed, 1)
    item_summary["target_stock_days"] = TARGET_DAYS
    item_summary["target_stock_qty"] = (
        item_summary["daily_forecast"] * TARGET_DAYS
    ).round()

    item_summary["demand_qty"] = (
        item_summary["target_stock_qty"] - item_summary["closing_stock"]
    ).clip(lower=0).round()

    item_summary["value"] = (
        item_summary["w_rate"] * item_summary["demand_qty"]
    ).round(2)

    item_summary["days_cover"] = (
        item_summary["closing_stock"] /
        item_summary["daily_forecast"].replace(0, 1)
    )

    # ===============================
    # SORT PURCHASE RECOMMENDATION
    # ===============================
    item_summary = item_summary.sort_values(
        by=["demand_qty", "value"],
        ascending=[False, False]
    )

    # ===============================
    # ACTIONS
    # ===============================
    actions = {}

    urgent = item_summary[
        (item_summary["movement"] == "Fast") &
        (item_summary["days_cover"] < 3)
    ].sort_values("days_cover")

    if not urgent.empty:
        r = urgent.iloc[0]
        actions["immediate"] = (
            f"Order {int(r.demand_qty)} units of {r.item_name} "
            f"(stock-out in {r.days_cover:.1f} days)"
        )
    else:
        actions["immediate"] = "No immediate stock-out risk detected"

    actions["promote"] = "Promote high-profit Normal movers"
    actions["reduce"] = "Reduce Slow-moving inventory"

    item_summary["forecast_30d_qty"] = (
        item_summary["daily_forecast"] * 30
    ).round()

    expected_profit_30d = (
        item_summary["forecast_30d_qty"] *
        (item_summary["total_profit"] /
         item_summary["total_qty"].replace(0, 1))
    ).sum()

    actions["forecast"] = (
        f"Expected ₹{expected_profit_30d/100000:.2f}L profit next 30 days"
    )

    # ===============================
    # RESPONSE
    # ===============================
    return jsonify({
        "is_liquor": IS_LIQUOR_FILE,

        "analysis_info": {
            "days_analysed": int(days_analysed),
            "files_uploaded": len(files),
            "records_analysed": int(len(sales)),
            "data_scope": "Session only"
        },

        "kpi": {
            "qty": int(item_summary["total_qty"].sum()),
            "revenue": round(item_summary["total_revenue"].sum(), 2),
            "profit": round(item_summary["total_profit"].sum(), 2)
        },

        "fast_items": {
            "labels": item_summary[item_summary["movement"] == "Fast"]
                .sort_values("total_qty", ascending=False)
                .head(10)["item_name"].tolist(),
            "values": item_summary[item_summary["movement"] == "Fast"]
                .sort_values("total_qty", ascending=False)
                .head(10)["total_qty"].tolist()
        },

        "profit_items": {
            "labels": item_summary.sort_values("total_profit", ascending=False)
                .head(10)["item_name"].tolist(),
            "values": item_summary.sort_values("total_profit", ascending=False)
                .head(10)["total_profit"].tolist()
        },

        "movement_breakdown": {
            "labels": movement_breakdown.index.tolist(),
            "values": movement_breakdown.values.tolist()
        },

        "purchase_table": item_summary[[
            "category",
            "item_name",
            "movement",
            "daily_forecast",
            "target_stock_days",
            "closing_stock",
            "target_stock_qty",
            "demand_qty",
            "value"
        ]].round(2).to_dict("records"),

        "forecast_30d": {
            "labels": item_summary["item_name"].tolist(),
            "values": item_summary["forecast_30d_qty"].tolist()
        },

        "actions": actions
    })


@app.route("/reset", methods=["POST"])
def reset():
    if os.path.exists(SESSION_FILE):
        os.remove(SESSION_FILE)
    return jsonify({"status": "reset"})


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False,
        use_reloader=False
    )
