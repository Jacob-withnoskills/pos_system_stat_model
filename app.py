
import pickle
import pandas as pd
import os
import sys
from datetime import datetime
import calendar
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.units import cm
from flask import send_file
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
import base64
import io

# ======================================================
# 🔥 DESKTOP SAFE PATH HANDLING (VERY IMPORTANT)
# ======================================================
def resource_path(relative_path):
    """
    Get absolute path for dev & PyInstaller EXE
    """
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)


# ======================================================
# 🔥 FORCE UTF-8 (PREVENT UnicodeEncodeError)
# ======================================================
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass


# 🔥 Prevent Flask/Click stdout crash in EXE
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

from flask import Flask, render_template, request, jsonify

app = Flask(__name__)

SESSION_FILE = "data/session_upload.csv"
SEASONALITY_PATH = "models\item_seasonality.pkl"  

# ======================================================
# LOAD SEASONALITY MODEL (SAFE)
# ======================================================
try:
    with open(SEASONALITY_PATH, "rb") as f:
        ITEM_SEASONALITY = pickle.load(f)
    print(f"Loaded seasonality for {len(ITEM_SEASONALITY)} items")
except Exception as e:
    ITEM_SEASONALITY = {}
    print("Seasonality model not loaded:", e)

# ======================================================
# DASHBOARD
# ======================================================
@app.route("/")
def dashboard():
    return render_template("dashboard.html")

# ======================================================
# UPLOAD & ANALYSIS
# ======================================================
@app.route("/upload", methods=["POST"])
def upload_files():
    files = request.files.getlist("files")
    dfs = []

    # ===============================
    # SAFE FILE LOAD (FIXES BadZipFile)
    # ===============================
    for f in files:
        name = f.filename.lower()

        try:
            if name.endswith(".csv"):
                df = pd.read_csv(f)

            elif name.endswith(".xlsx"):
                try:
                    df = pd.read_excel(f, engine="openpyxl")
                except Exception:
                    # Fake Excel → CSV
                    f.seek(0)
                    df = pd.read_csv(f)

            elif name.endswith(".xls"):
                try:
                    df = pd.read_excel(f, engine="xlrd")
                except Exception:
                    f.seek(0)
                    df = pd.read_csv(f, sep="\t")

            else:
                return jsonify({"error": f"Unsupported file: {f.filename}"}), 400

        except Exception as e:
            return jsonify({
                "error": f"Failed to read {f.filename}",
                "details": str(e)
            }), 400

        dfs.append(df)

    sales = pd.concat(dfs, ignore_index=True)

    # ===============================
    # COLUMN NORMALIZATION
    # ===============================
    sales.columns = sales.columns.str.strip().str.lower()

    sales.rename(columns={
        "net_qty": "qty",
        "r_amt": "amount",
        "profit": "profit",
        "closing_stock": "closing_stock",
        "w_rate": "w_rate",
        "gp_index_no": "gp_index_no",
        "date": "date"
    }, inplace=True)

    sales = sales.loc[:, ~sales.columns.duplicated()]

    

    # ===============================
    # ITEM NAME CLEANING (CRITICAL)
    # ===============================
    if "item_name" in sales.columns:
        sales["item_name"] = (
            sales["item_name"]
            .astype(str)
            .str.replace(r"_x000D_", " ", regex=True)
            .str.replace(r"\s+", " ", regex=True)
            .str.strip()
        )

        # Remove trailing numeric garbage
        sales["item_name"] = sales["item_name"].str.split(r"\s\d{2,}").str[0]

    # Drop bad rows
    sales = sales[
        sales["item_name"].notna() &
        (sales["item_name"] != "") &
        (sales["item_name"].str.lower() != "nan")
    ]

    # ===============================
    # FILE TYPE
    # ===============================
    IS_LIQUOR_FILE = (
    sales["category"].str.contains("liquor", case=False, na=False).any()
    if "category" in sales.columns
    else False
)

    # ===============================
    # NUMERIC CLEAN
    # ===============================
    for col in ["qty", "amount", "profit", "closing_stock", "w_rate"]:
        if col in sales.columns:
            sales[col] = (
                sales[col]
                .astype(str)
                .str.replace(",", "", regex=False)
            )
            sales[col] = pd.to_numeric(sales[col], errors="coerce")

    sales = sales[
        (sales["qty"].fillna(0) > 0) &
        (sales["amount"].fillna(0) > 0)
    ]

    sales["date"] = pd.to_datetime(
        sales.get("date"), errors="coerce", dayfirst=True
    )

    sales["w_rate"] = sales.get("w_rate", 0).fillna(0)
    sales["closing_stock"] = sales.get("closing_stock", 0).fillna(0)

    # ===============================
    # 🔥 PROFIT FIX (NO INFLATION)
    # ===============================
    if "profit" not in sales.columns or sales["profit"].isna().all():
        sales["profit"] = sales["amount"] - (sales["qty"] * sales["w_rate"])
    sales["profit"] = sales["profit"].fillna(0)

    # 🔥 Overwrite session (prevents KPI growth bug)
    os.makedirs("data", exist_ok=True)
    sales.to_csv(SESSION_FILE, index=False)
    

    # ===============================
    # CATEGORY
    # ===============================
    
    def derive_category(gp):
        if not isinstance(gp, str):
            return "Unknown"
        gp = gp.upper().strip()
        if gp.startswith("I/"): return "Cat-1"
        if gp.startswith("II/"): return "Cat-2"
        if gp.startswith("III/"): return "Cat-3"
        if gp.startswith("IV/"): return "Cat-4"
        if gp.startswith("V/"): return "Liq"
        if gp.startswith("VI/"): return "Cat-6"
        return "Unknown"

    if IS_LIQUOR_FILE:
        sales["_rank"] = sales.groupby("item_name")["qty"].rank(pct=True)
        sales["category"] = sales["_rank"].apply(
            lambda p: "Top Liquor" if p >= 0.7 else "Liquor"
        )
        sales.drop(columns="_rank", inplace=True)
    else:
        sales["category"] = sales["gp_index_no"].apply(derive_category)

    # ===============================
    # ITEM SUMMARY
    # ===============================
    group_cols = ["category", "item_name"]

    if "index" in sales.columns:
        group_cols.insert(0, "index")
    
    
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
    # MOVEMENT
    # ===============================
    item_summary["qty_rank_pct"] = item_summary["total_qty"].rank(pct=True)
    item_summary["movement"] = item_summary["qty_rank_pct"].apply(
        lambda p: "Fast" if p >= 0.7 else "Normal" if p >= 0.3 else "Slow"
    )

    movement_breakdown = (
        item_summary
        .groupby("movement")["total_qty"]
        .sum()
        .reindex(["Fast", "Normal", "Slow"], fill_value=0)
    )

    # ===============================
    # FORECAST
    # ===============================
    days_analysed = max(
       (sales["date"].max() - sales["date"].min()).days + 1, 1
     )

# 🔥 ALWAYS create daily_forecast FIRST
    item_summary["daily_forecast"] = (
    item_summary["total_qty"] / days_analysed
    )

    # Target stock logic
    item_summary["target_stock_days"] = 30

    item_summary["target_stock_qty"] = (
    item_summary["daily_forecast"] *
    item_summary["target_stock_days"]
    ).round()

    # Demand
    item_summary["demand_qty"] = (
    item_summary["target_stock_qty"] -
    item_summary["closing_stock"]
    ).clip(lower=0)

    # Stock value
    item_summary["value"] = (
    item_summary["w_rate"] *
    item_summary["demand_qty"]
    ).round(2)

    # Days cover
    item_summary["days_cover"] = (
    item_summary["closing_stock"] /
    item_summary["daily_forecast"].replace(0, 1)
)
    # ===============================
    # 🔥 KPI CALCULATIONS (SAFE POSITION)
    # ===============================

    # Total brands
    total_brands = item_summary["item_name"].nunique()

    # Total stock value
    total_stock_value = (
    item_summary["closing_stock"] * item_summary["w_rate"]
    ).sum()

    # Overstock logic
    item_summary["overstock_qty"] = (
    item_summary["closing_stock"] -
    item_summary["target_stock_qty"]
    ).clip(lower=0)

    item_summary["overstock_value"] = (
    item_summary["overstock_qty"] * item_summary["w_rate"]
    )

    overstocked_items = item_summary[item_summary["overstock_qty"] > 0]

    overstocked_brands = overstocked_items["item_name"].nunique()
    overstocked_value = overstocked_items["overstock_value"].sum()

    # ===============================
    # SYSTEM RECOMMENDATIONS (REAL)
    # ===============================
    actions = {}

    urgent = item_summary[
        (item_summary["movement"] == "Fast") &
        (item_summary["days_cover"] < 3)
    ].sort_values("days_cover")

    actions["immediate"] = (
        f"Order {int(urgent.iloc[0].demand_qty)} units of {urgent.iloc[0].item_name}"
        if not urgent.empty else
        "No immediate stock-out risk detected"
    )

    actions["promote"] = (
        f"Promote {item_summary.sort_values('total_profit', ascending=False).iloc[0].item_name}"
        if not item_summary.empty else "-"
    )

    slow = item_summary[item_summary["movement"] == "Slow"]
    actions["reduce"] = (
        f"Reduce stock of {slow.sort_values('closing_stock', ascending=False).iloc[0].item_name}"
        if not slow.empty else "-"
    )

    expected_profit = (
        item_summary["daily_forecast"] * 30 *
        (item_summary["total_profit"] /
         item_summary["total_qty"].replace(0, 1))
    ).sum()

    actions["forecast"] = f"Expected ₹{expected_profit:,.0f} profit in next 30 days"

    # ===============================
# ITEM LIST FOR UI DROPDOWN (NEW)
# ===============================
    items = (
    sales["item_name"]
    .dropna()
    .astype(str)
    .str.strip()
    .unique()
    .tolist()
    )

    # ===============================
    # ADVANCED KPI (NEW – SAFE)
    # ===============================
    risk_priority = {"High": 3, "Medium": 2, "Low": 1}
    inventory_turnover = (
        item_summary["total_qty"].sum() /
        item_summary["closing_stock"].replace(0, 1).sum()
    )

    avg_days_cover = item_summary["days_cover"].replace([float("inf")], 0).mean()

    lost_sales_pct = (
        (item_summary["demand_qty"] > 0).sum() /
        max(len(item_summary), 1)
    ) * 100

    forecast_30_total = int((item_summary["daily_forecast"] * 30).sum())
    forecast_60_total = int((item_summary["daily_forecast"] * 60).sum())

    kpi_advanced = {
        "inventory_turnover": round(inventory_turnover, 2),
        "lost_sales_pct": round(lost_sales_pct, 1),
        "avg_days_cover": round(avg_days_cover, 1),
        "overstock_value": round(overstocked_value, 2),
        "forecast_30d": forecast_30_total,
        "forecast_60d": forecast_60_total
    }


    daily_actual = (
    sales.groupby(sales["date"].dt.date)["qty"]
    .sum()
    .tail(30)
)

    actual_dates = daily_actual.index.tolist()
    actual_values = daily_actual.tolist()

    last_date = actual_dates[-1] if actual_dates else datetime.today().date()
    avg_daily = daily_actual.mean() if not daily_actual.empty else 0

    future_30 = [
    (last_date + pd.Timedelta(days=i)).strftime("%Y-%m-%d")
    for i in range(1, 31)
]

    future_60 = [
    (last_date + pd.Timedelta(days=i)).strftime("%Y-%m-%d")
    for i in range(31, 61)
]

    labels = (
    [d.strftime("%Y-%m-%d") for d in actual_dates]
    + future_30
    + future_60
)

    actual_vs_forecast = {
    "labels": labels,

    "actual": actual_values + [None] * 60,

    "f30": (
        [None] * len(actual_values)
        + [round(avg_daily)] * 30
        + [None] * 30
    ),

    "f60": (
        [None] * (len(actual_values) + 30)
        + [round(avg_daily * 1.1)] * 30
    ),

   "table": (
    item_summary.assign(
        forecast_30d=(item_summary["daily_forecast"] * 30).round().astype(int),
        forecast_60d=(item_summary["daily_forecast"] * 60).round().astype(int),
        reorder_point=(item_summary["daily_forecast"] * 7).round().astype(int),
        risk=item_summary["days_cover"].apply(
            lambda d: "High" if d < 3 else "Medium" if d < 7 else "Low"
        )
    )
    .assign(
        risk_rank=lambda x: x["risk"].map(risk_priority)
    )
    .sort_values(
        by=["risk_rank", "forecast_30d"],
        ascending=[False, False]   # 🔥 High → Medium → Low, then demand
    )
    [
        [
            "category",
            "item_name",
            "daily_forecast",
            "forecast_30d",
            "forecast_60d",
            "reorder_point",
            "risk"
        ]
    ]
    .rename(columns={
        "item_name": "item",
        "daily_forecast": "avg_daily_sales"
    })
    .to_dict("records")
)
    }

    # ===============================
    # RESPONSE
    # ===============================
    return jsonify({
    "is_liquor": IS_LIQUOR_FILE,
    "items": sorted(items),

    "analysis_info": {
        "days_analysed": int(days_analysed),
        "files_uploaded": len(files),
        "records_analysed": int(len(sales)),
        "data_scope": "Session only"
    },

    "kpi": {
        "qty": int(item_summary["total_qty"].sum()),
        "revenue": round(item_summary["total_revenue"].sum(), 2),
        "profit": round(item_summary["total_profit"].sum(), 2),
        "total_brands": int(total_brands),
        "total_stock_value": round(total_stock_value, 2),
        "overstocked_brands": int(overstocked_brands),
        "overstocked_value": round(overstocked_value, 2)
    },

    "kpi_advanced": {
        "inventory_turnover": round(
            item_summary["total_qty"].sum() /
            max(item_summary["closing_stock"].sum(), 1), 2
        ),
        "lost_sales_pct": round(
            (item_summary["demand_qty"] > 0).sum() /
            max(len(item_summary), 1) * 100, 1
        ),
        "avg_days_cover": round(
            item_summary["days_cover"].replace([float("inf")], 0).mean(), 1
        ),
        "overstock_value": round(overstocked_value, 2),
        "forecast_30d": int((item_summary["daily_forecast"] * 30).sum()),
        "forecast_60d": int((item_summary["daily_forecast"] * 60).sum())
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
            .head(10)["total_profit"].round(2).tolist()
    },

    "movement_breakdown": {
        "labels": movement_breakdown.index.tolist(),
        "values": movement_breakdown.values.tolist()
    },

    "forecast_30d": {
        "labels": item_summary["item_name"].tolist(),
        "values": (item_summary["daily_forecast"] * 30).round().tolist()
    },

    "actual_vs_forecast": actual_vs_forecast,

    "purchase_table": item_summary.sort_values(
        ["demand_qty", "value"], ascending=[False, False]
    ).round(2).to_dict("records"),

    "actions": actions
})

@app.route("/sales-trends")
def sales_trends():

    if not os.path.exists(SESSION_FILE):
        return jsonify({
            "periods": [],
            "total_sales": 0,
            "period_count": 0
        })

    sales = pd.read_csv(SESSION_FILE)
    sales["date"] = pd.to_datetime(sales["date"], errors="coerce")
    sales = sales.dropna(subset=["date", "qty"])

    # ---------- DAILY SALES ----------
    daily = (
        sales.groupby(sales["date"].dt.date)["qty"]
        .sum()
        .reset_index()
        .rename(columns={"date": "day", "qty": "sales"})
    )

    daily["day"] = pd.to_datetime(daily["day"])
    daily = daily.sort_values("day")

    total_sales = int(daily["sales"].sum())

    # ---------- BUILD ROLLING 30-DAY PERIODS ----------
    periods = []
    end = daily["day"].max()

    for _ in range(3):
        start = end - pd.Timedelta(days=29)
        window = daily[(daily["day"] >= start) & (daily["day"] <= end)]

        if window.empty:
            break

        periods.append({
            "label": f"{start.strftime('%b %d')}–{end.strftime('%b %d %Y')}",
            "range": f"{start.strftime('%d-%b')} → {end.strftime('%d-%b')}",
            "dates": window["day"].dt.strftime("%d-%b").tolist(),
            "values": window["sales"].tolist()
        })

        end = start - pd.Timedelta(days=1)

    return jsonify({
        "periods": periods[::-1],  
        "total_sales": total_sales,
        "period_count": len(periods)
    })

# ======================================================
# 🔥 SEASONAL TREND PER PRODUCT (NEW)
# ======================================================
from datetime import datetime
import calendar
def normalize_item(x):
    return " ".join(str(x).lower().strip().split())

@app.route("/seasonal-trend")
def seasonal_trend():

    item = request.args.get("item", "").strip()
    current_month = datetime.now().month

    # ===============================
    # HARD FAILSAFE
    # ===============================
    if not item or not ITEM_SEASONALITY or not os.path.exists(SESSION_FILE):
        return jsonify({
            "labels": [],
            "values": [],
            "current_month": current_month
        })

    # ===============================
    # SAFE ITEM MATCH (NORMALIZED)
    # ===============================
    def normalize(x):
        return " ".join(str(x).lower().strip().split())

    lookup = {normalize(k): k for k in ITEM_SEASONALITY.keys()}
    key = lookup.get(normalize(item))

    if not key:
        return jsonify({
            "labels": [],
            "values": [],
            "current_month": current_month
        })

    item_data = ITEM_SEASONALITY[key]
    seasonal_index = {
        int(m): float(v)
        for m, v in item_data.get("seasonal_index", {}).items()
    }

    peak_month = item_data.get("peak_month")

    # ===============================
    # BASE DEMAND (MONTHLY)
    # ===============================
    sales = pd.read_csv(SESSION_FILE)
    sales["date"] = pd.to_datetime(sales["date"], errors="coerce")

    df = sales[
        sales["item_name"].astype(str).apply(normalize) == normalize(key)
    ]

    if df.empty:
        return jsonify({
            "labels": [],
            "values": [],
            "current_month": current_month
        })

    df["month"] = df["date"].dt.to_period("M")
    monthly_qty = df.groupby("month")["qty"].sum()

    base_demand = monthly_qty.mean()
    if pd.isna(base_demand) or base_demand <= 0:
        base_demand = df["qty"].mean()

    if pd.isna(base_demand) or base_demand <= 0:
        base_demand = 1  # ultimate fallback

    # ===============================
    # SEASONALLY ADJUSTED FORECAST
    # ===============================
    labels = []
    values = []

    for i in range(12):
        month_no = (current_month + i - 1) % 12 + 1
        factor = seasonal_index.get(month_no, 1.0)

        forecast_qty = base_demand * factor
        forecast_qty = max(int(round(forecast_qty)), 1)

        labels.append(calendar.month_abbr[month_no])
        values.append(forecast_qty)

    return jsonify({
        "item": key,
        "labels": labels,
        "values": values,
        "current_month": current_month,
        "peak_month": peak_month,
        "base_demand": round(base_demand, 2)
    })


@app.route("/export/excel")
def export_excel():
    if not os.path.exists(SESSION_FILE):
        return jsonify({"error": "No data to export"}), 400

    df = pd.read_csv(SESSION_FILE)

    output_path = os.path.join("data", "sales_export.xlsx")
    os.makedirs("data", exist_ok=True)

    with pd.ExcelWriter(output_path, engine="xlsxwriter") as writer:
        df.to_excel(writer, index=False, sheet_name="Sales Data")

    return jsonify({
        "status": "ok",
        "file": output_path
    })
@app.route("/export/pdf", methods=["POST"])
def export_pdf():
    if not os.path.exists(SESSION_FILE):
        return jsonify({"error": "No data to export"}), 400

    payload = request.get_json(silent=True) or {}
    images = payload.get("images", {})

    df = pd.read_csv(SESSION_FILE)
    df["date"] = pd.to_datetime(df["date"], errors="coerce")

    # ===============================
    # KPI CALCULATIONS
    # ===============================
    days = max((df["date"].max() - df["date"].min()).days + 1, 1)
    df["daily_forecast"] = df["qty"] / days
    df["days_cover"] = df["closing_stock"] / df["daily_forecast"].replace(0, 1)

    total_qty = int(df["qty"].sum())
    total_revenue = df["amount"].sum()
    total_profit = df["profit"].sum()

    item_summary = (
        df.groupby("item_name")
        .agg(
            avg_daily=("daily_forecast", "mean"),
            forecast_30=("daily_forecast", lambda x: int(x.mean() * 30)),
            forecast_60=("daily_forecast", lambda x: int(x.mean() * 60)),
            days_cover=("days_cover", "mean"),
        )
        .reset_index()
        .sort_values("days_cover")
    )

    # ===============================
    # PDF SETUP
    # ===============================
    output_dir = "data"
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "Daily_Sales_Dashboard.pdf")

    c = canvas.Canvas(output_path, pagesize=A4)
    width, height = A4

    title = HexColor("#0aa37f")

    def header(text):
        c.setFont("Helvetica-Bold", 18)
        c.setFillColor(title)
        c.drawString(40, height - 40, text)
        c.setFillColorRGB(0, 0, 0)

    def section(text, y):
        c.setFont("Helvetica-Bold", 13)
        c.drawString(40, y, text)
        c.line(40, y - 4, width - 40, y - 4)

    def text(x, y, value):
        c.setFont("Helvetica", 11)
        c.drawString(x, y, str(value))

    # ===============================
    # PAGE 1 — KPI SUMMARY
    # ===============================
    header("Daily Sales Dashboard — Summary")

    y = height - 90
    section("Key Performance Indicators", y)
    y -= 30

    kpis = [
        ("Total Quantity Sold", total_qty),
        ("Total Revenue", f"₹ {total_revenue:,.2f}"),
        ("Total Profit", f"₹ {total_profit:,.2f}"),
        ("Items Analysed", df["item_name"].nunique()),
    ]

    for k, v in kpis:
        text(60, y, f"{k}: {v}")
        y -= 18

    # ===============================
    # PAGE 2 — RISK TABLE
    # ===============================
    c.showPage()
    header("Stock Risk Analysis")

    y = height - 90
    section("High Risk Items (Low Days Cover)", y)
    y -= 30

    c.setFont("Helvetica-Bold", 11)
    c.drawString(40, y, "Item")
    c.drawRightString(420, y, "Days Cover")
    y -= 12
    c.line(40, y, width - 40, y)
    y -= 14

    c.setFont("Helvetica", 10)
    for _, r in item_summary.head(15).iterrows():
        if y < 60:
            c.showPage()
            header("Stock Risk Analysis (cont.)")
            y = height - 90

        c.drawString(40, y, r["item_name"][:40])
        c.drawRightString(420, y, f"{r['days_cover']:.1f}")
        y -= 14

    # ===============================
    # PAGE 3+ — CHARTS
    # ===============================
    c.showPage()
    header("Dashboard Charts")

    y = height - 90

    for name, img in images.items():
        if not img or "," not in img:
            continue

        if y < 260:
            c.showPage()
            header("Dashboard Charts (cont.)")
            y = height - 90

        img_data = base64.b64decode(img.split(",")[1])
        img_reader = ImageReader(io.BytesIO(img_data))

        c.drawImage(
            img_reader,
            40,
            y - 180,
            width=width - 80,
            height=160,
            preserveAspectRatio=True,
            mask="auto"
        )

        y -= 200

    c.save()

    return send_file(
        output_path,
        as_attachment=True,
        download_name="Daily_Sales_Dashboard.pdf",
        mimetype="application/pdf"
    )

# ======================================================
# RESET
# ======================================================
@app.route("/reset", methods=["POST"])
def reset():
    if os.path.exists(SESSION_FILE):
        os.remove(SESSION_FILE)
    return jsonify({"status": "reset"})

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
