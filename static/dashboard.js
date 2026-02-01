let groceryFastChart, liquorFastChart;
let profitChart, categoryChart, donutChart, forecastChart;
let salesTrendChart = null;
let itemTrendChart;
let actualForecastChart = null;  
let IS_LIQUOR = false;
let currentPeriodMode = 3;

// ===============================
// HELPERS
// ===============================
function formatINR(value) {
    return "₹" + Number(value || 0).toLocaleString("en-IN");
}

function destroyChart(chart) {
    if (chart) chart.destroy();
}
const fileInput = document.getElementById("fileInput");
const folderInput = document.getElementById("folderInput");

const fileNameFiles = document.getElementById("fileNameFiles");
const fileNameFolder = document.getElementById("fileNameFolder");

/* ---------- FILE PICK ---------- */
fileInput.addEventListener("change", () => {
    if (fileInput.files.length === 0) {
        fileNameFiles.textContent = "No files selected";
    } else if (fileInput.files.length === 1) {
        fileNameFiles.textContent = fileInput.files[0].name;
    } else {
        fileNameFiles.textContent = `${fileInput.files.length} files selected`;
    }
});

/* ---------- FOLDER PICK ---------- */
folderInput.addEventListener("change", () => {
    if (folderInput.files.length === 0) {
        fileNameFolder.textContent = "No folder selected";
    } else {
        fileNameFolder.textContent =
            `${folderInput.files.length} files in folder`;
    }
});

// ===============================
// UPLOAD FILES + FOLDER 
// ===============================
function uploadSelected() {

    const filesFromPicker = Array.from(fileInput.files || []);
    const filesFromFolder = Array.from(folderInput.files || []);

    const allFiles = [...filesFromPicker, ...filesFromFolder];

    if (allFiles.length === 0) {
        alert("Please select files or a folder first");
        return;
    }

    const fd = new FormData();
    allFiles.forEach(file => {
        fd.append("files", file);
    });

    fetch("/upload", {
        method: "POST",
        body: fd
    })
        .then(res => res.json())
        .then(data => {
            updateDashboard(data);
            populateItemDropdown(data.items);
            loadSalesTrends();
        })
        .catch(err => {
            console.error("Upload failed:", err);
            alert("Upload failed");
        });
}

// ===============================
// SALES TREND CONTROLS
// ===============================
function setPeriodMode(n) {
    currentPeriodMode = n;
    document.querySelectorAll(".trend-btn").forEach(b => b.classList.remove("active"));
    event.target.classList.add("active");
    loadSalesTrends();
}

function loadSalesTrends() {
    fetch("/sales-trends")
        .then(res => res.json())
        .then(data => renderSalesTrend(data))
        .catch(err => console.error("Sales trend error:", err));
}

function renderSalesTrend(data) {
    if (!data.periods || data.periods.length === 0) return;

    const periods = data.periods.slice(-currentPeriodMode);
    const ctx = document.getElementById("salesTrendChart").getContext("2d");

    const colors = ["#4dabf7", "#ff6b6b", "#00e676"];

    const datasets = periods.map((p, i) => ({
        label: p.label,
        data: p.values,
        borderColor: colors[i],
        backgroundColor: colors[i],
        tension: 0.4,
        pointRadius: 4,
        fill: false
    }));

    const labels = periods[periods.length - 1].dates;

    destroyChart(salesTrendChart);

    salesTrendChart = new Chart(ctx, {
        type: "line",
        data: { labels, datasets },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
                x: { grid: { display: false } },
                y: { beginAtZero: true }
            }
        }
    });

    periods.forEach((p, i) => {
        document.getElementById(`p${i + 1}-name`).innerText = p.label;
        document.getElementById(`p${i + 1}-range`).innerText = p.range;
    });

    // Hide unused chips
    for (let i = periods.length + 1; i <= 3; i++) {
        document.getElementById(`p${i}-name`).innerText = "";
        document.getElementById(`p${i}-range`).innerText = "";
    }

    // KPIs
    document.getElementById("totalSales").innerText =
        data.total_sales.toLocaleString();

    document.getElementById("periodCount").innerText =
        periods.length;
}


// ===============================
// UPDATE DASHBOARD (CORE) – SAFE
// ===============================
function updateDashboard(data) {

    if (!data || !data.kpi) {
        console.error("Invalid dashboard data:", data);
        return;
    }

    IS_LIQUOR = data.is_liquor === true;
    toggleView(IS_LIQUOR);

    /* ===============================
       KPIs
    =============================== */
    if (IS_LIQUOR) {

        document.getElementById("liq-totalQty").innerText =
            data.kpi.qty ?? 0;

        document.getElementById("liq-profit").innerText =
            formatINR(data.kpi.profit ?? 0);

    } else {

        document.getElementById("totalQty").innerText =
            data.kpi.qty ?? 0;

        document.getElementById("revenue").innerText =
            formatINR(data.kpi.revenue ?? 0);

        document.getElementById("profit").innerText =
            formatINR(data.kpi.profit ?? 0);

        document.getElementById("totalBrands").innerText =
            data.kpi.total_brands ?? 0;

        document.getElementById("totalStockValue").innerText =
            formatINR(data.kpi.total_stock_value ?? 0);

        document.getElementById("overstockedBrands").innerText =
            data.kpi.overstocked_brands ?? 0;

        document.getElementById("overstockedValue").innerText =
            formatINR(data.kpi.overstocked_value ?? 0);

        /* ---------- ADVANCED KPIs (OPTIONAL) ---------- */
        const adv = data.kpi_advanced || {};

        if (document.getElementById("kpiTurnover"))
            document.getElementById("kpiTurnover").innerText =
                adv.inventory_turnover?.toFixed(2) ?? "–";

        if (document.getElementById("kpiLostSales"))
            document.getElementById("kpiLostSales").innerText =
                adv.lost_sales_pct ? adv.lost_sales_pct + "%" : "–";

        if (document.getElementById("kpiDaysCover"))
            document.getElementById("kpiDaysCover").innerText =
                adv.avg_days_cover?.toFixed(1) ?? "–";

        if (document.getElementById("kpiF30"))
            document.getElementById("kpiF30").innerText =
                adv.forecast_30d ?? "–";

        if (document.getElementById("kpiF60"))
            document.getElementById("kpiF60").innerText =
                adv.forecast_60d ?? "–";
    }

    /* ===============================
       ACTIONS (SAFE)
    =============================== */
    const actions = data.actions || {};

    if (IS_LIQUOR) {

        document.getElementById("liquor-immediate").innerText =
            "🔥 " + (actions.immediate ?? "–");

        document.getElementById("liquor-forecast").innerText =
            "🎯 " + (actions.forecast ?? "–");

    } else {

        document.getElementById("grocery-immediate").innerText =
            "🔥 " + (actions.immediate ?? "–");

        document.getElementById("grocery-promote").innerText =
            "💰 " + (actions.promote ?? "–");

        document.getElementById("grocery-reduce").innerText =
            "📦 " + (actions.reduce ?? "–");

        document.getElementById("grocery-forecast").innerText =
            "🎯 " + (actions.forecast ?? "–");
    }

    /* ===============================
       RENDER CHARTS (DELAYED)
    =============================== */
    setTimeout(() => {
        try {
            renderCharts(data);
        } catch (e) {
            console.error("Chart rendering failed:", e);
        }
    }, 60);
}
/* ======================================================
   ACTUAL vs FORECAST
====================================================== */
function drawActualVsForecast(data) {
    destroyChart(actualForecastChart);
    const ctx = document.getElementById("actualForecastChart")?.getContext("2d");
    if (!ctx) return;

    actualForecastChart = new Chart(ctx, {
        type: "line",
        data: {
            labels: data.labels || [],
            datasets: [
                { label: "Actual", data: data.actual || [], borderColor: "#42a5f5" },
                { label: "Forecast 30d", data: data.f30 || [], borderDash: [6,4], borderColor: "#00e676" },
                { label: "Forecast 60d", data: data.f60 || [], borderDash: [6,4], borderColor: "#ff7043" }
            ]
        },
        options: { responsive: true, maintainAspectRatio: false }
    });
}

/* ======================================================
   FORECAST TABLE
====================================================== */
function renderForecastTable(rows) {
    const tbody = document.querySelector("#forecastTable tbody");
    if (!tbody || !rows || !rows.length) return;

    tbody.innerHTML = "";

    const CATEGORY_ORDER = ["Cat-1", "Cat-2", "Cat-3", "Cat-4", "Liq", "Cat-6"];

    CATEGORY_ORDER.forEach(category => {

        const categoryRows = rows.filter(r => r.category === category);
        if (!categoryRows.length) return;

    
        const catRow = document.createElement("tr");
        catRow.classList.add("category-row");
        catRow.innerHTML = `
            <td colspan="7" style="
                font-weight: bold;
                background: rgba(0,255,150,0.08);
                color: #9fffd0;
            ">
                ${category === "Liq" ? "Liquor" : category}
            </td>
        `;
        tbody.appendChild(catRow);

        // 🔹 S.No RESET PER CATEGORY
        let indexCounter = 1;

        categoryRows.forEach(r => {

            const riskColor =
                r.risk === "High" ? "#ff5252" :
                    r.risk === "Medium" ? "#ffa726" :
                        "#00e676";

            const tr = document.createElement("tr");
            tr.innerHTML = `
                <td>${indexCounter++}</td>
                <td>${r.item}</td>
                <td>${Number(r.avg_daily_sales).toFixed(2)}</td>
                <td>${r.forecast_30d}</td>
                <td>${r.forecast_60d}</td>
                <td>${r.reorder_point}</td>
                <td style="color:${riskColor}; font-weight:600;">
                    ${r.risk}
                </td>
            `;
            tbody.appendChild(tr);
        });
    });
}

// ===============================
// ITEM DROPDOWN (SEASONAL)
// ===============================
function populateItemDropdown(items) {
    console.log("Items for dropdown:", items);

    const select = document.getElementById("itemSelect");
    const card = document.getElementById("itemFilterCard");

    select.innerHTML = `<option value="">Select Item</option>`;

    if (!items || items.length === 0) {
        console.warn("No items received from backend");
        return;
    }

    items.forEach(item => {
        const opt = document.createElement("option");
        opt.value = item;
        opt.textContent = item;
        select.appendChild(opt);
    });

    // 🔥 FORCE SHOW CARD
    card.style.display = "block";
}

// ===============================
// LOAD SEASONAL TREND
// ===============================
function loadItemTrend() {
    const item = document.getElementById("itemSelect").value;
    console.log("Clicked View Trend for:", item);

    if (!item) {
        alert("Select an item first");
        return;
    }

    fetch(`/seasonal-trend?item=${encodeURIComponent(item)}`)
        .then(res => res.json())
        .then(data => {
            console.log("Seasonal API response:", data);
            drawSeasonalTrend(data);
        })
        .catch(err => {
            console.error("Seasonal fetch failed:", err);
            alert("Failed to load seasonal trend");
        });
}

// ===============================
// DRAW SEASONAL TREND
// ===============================
function drawSeasonalTrend(data) {
    console.log("Rendering seasonal line chart:", data);

    if (!data || !data.labels || !data.values || data.labels.length === 0) {
        alert("No seasonal data available for this item");
        return;
    }

    const canvas = document.getElementById("itemTrendChart");
    const ctx = canvas.getContext("2d");

    canvas.style.display = "block";
    canvas.height = 350;

    if (itemTrendChart) {
        itemTrendChart.destroy();
    }

    // Point color: highlight current month
    const pointColors = data.labels.map((_, i) =>
        i + 1 === data.current_month ? "#ff5252" : "#00e676"
    );

    itemTrendChart = new Chart(ctx, {
        type: "line",
        data: {
            labels: data.labels,
            datasets: [{
                label: "Seasonal Demand Forecast",
                data: data.values,
                borderColor: "#00e676",
                backgroundColor: "rgba(0, 230, 118, 0.15)",
                pointBackgroundColor: pointColors,
                pointRadius: 5,
                pointHoverRadius: 7,
                tension: 0.4,             
                fill: true                 
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: ctx => ` ${ctx.raw} units`
                    }
                }
            },
            scales: {
                y: {
                    beginAtZero: true,
                    ticks: { precision: 0 }
                }
            }
        }
    });
}

// ===============================
// CHART RENDERING (SAFE + EXTENDED)
// ===============================
function renderCharts(data) {

    /* ---------- FAST MOVING ---------- */
    if (data.fast_items) {
        if (IS_LIQUOR) {
            drawLiquorFastMoving(
                data.fast_items.labels || [],
                data.fast_items.values || []
            );
        } else {
            drawGroceryFastMoving(
                data.fast_items.labels || [],
                data.fast_items.values || []
            );
        }
    }

    /* ---------- GROCERY ONLY ---------- */
    if (!IS_LIQUOR) {

        if (data.profit_items) {
            drawProfit(
                data.profit_items.labels || [],
                data.profit_items.values || []
            );
        }

        if (data.movement_breakdown) {
            drawCategory(
                data.movement_breakdown.labels || [],
                data.movement_breakdown.values || []
            );
        }

        if (data.kpi?.qty !== undefined) {
            drawDonut(data.kpi.qty, 0);
        }

    } else {
        destroyChart(profitChart);
        destroyChart(categoryChart);
        destroyChart(donutChart);
    }

    /* ---------- FORECAST ---------- */
    if (!IS_LIQUOR && data.forecast_30d) {
        drawForecast(
            data.forecast_30d.labels || [],
            data.forecast_30d.values || []
        );
    } else {
        destroyChart(forecastChart);
    }

    /* ---------- ACTUAL vs FORECAST (NEW) ---------- */
    if (!IS_LIQUOR && data.actual_vs_forecast) {
        drawActualVsForecast(data.actual_vs_forecast);
        renderForecastTable(data.actual_vs_forecast.table || []);
    }

    /* ---------- PURCHASE TABLE ---------- */
    if (data.purchase_table) {
        if (IS_LIQUOR) {
            renderLiquorPurchaseTable(data.purchase_table);
        } else {
            renderGroceryPurchaseTable(data.purchase_table);
            renderDemandPredictionTable(data.purchase_table);
        }
    }

    /* ---------- DATA ANALYSED ---------- */
    if (!IS_LIQUOR && data.analysis_info) {
        document.getElementById("daysAnalysed").innerText =
            data.analysis_info.days_analysed ?? "–";

        document.getElementById("filesUploaded").innerText =
            data.analysis_info.files_uploaded ?? "–";

        document.getElementById("recordsAnalysed").innerText =
            data.analysis_info.records_analysed ?? "–";

        document.getElementById("dataScope").innerText =
            data.analysis_info.data_scope ?? "–";
    }
}

// ===============================
// VIEW TOGGLING
// ===============================
function toggleView(isLiquor) {
    document.getElementById("groceryView").style.display =
        isLiquor ? "none" : "block";

    document.getElementById("liquorView").style.display =
        isLiquor ? "block" : "none";
}

// ===============================
// SAFE DESTROY
// ===============================
function destroyChart(chart) {
    if (chart) chart.destroy();
}

// ===============================
// FAST MOVERS (🔥 HORIZONTAL BAR)
// ===============================
function drawGroceryFastMoving(labels, values) {
    destroyChart(groceryFastChart);
    groceryFastChart = new Chart(
        document.getElementById("groceryFastMovingChart"),
        {
            type: "bar",
            data: {
                labels,
                datasets: [{
                    data: values,
                    backgroundColor: "#00e676"
                }]
            },
            options: {
                indexAxis: "y", 
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } }
            }
        }
    );
}

function drawLiquorFastMoving(labels, values) {
    destroyChart(liquorFastChart);
    liquorFastChart = new Chart(
        document.getElementById("liquorFastMovingChart"),
        {
            type: "bar",
            data: {
                labels,
                datasets: [{
                    data: values,
                    backgroundColor: "#ab47bc"
                }]
            },
            options: {
                indexAxis: "y", 
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } }
            }
        }
    );
}

// ===============================
// PROFIT (GROCERY)
// ===============================
function drawProfit(labels, values) {
    destroyChart(profitChart);
    profitChart = new Chart(
        document.getElementById("profitChart"),
        {
            type: "bar",
            data: {
                labels,
                datasets: [{
                    data: values,
                    backgroundColor: "#ffc107"
                }]
            },
            options: {
                indexAxis: "y", 
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } }
            }
        }
    );
}

// ===============================
// CATEGORY (GROCERY)
// ===============================
function drawCategory(labels, values) {
    destroyChart(categoryChart);
    categoryChart = new Chart(
        document.getElementById("categoryChart"),
        {
            type: "pie",
            data: {
                labels,
                datasets: [{
                    data: values,
                    backgroundColor: [
                        "#00e676",
                        "#1e88e5",
                        "#e53935"
                    ]
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false
            }
        }
    );
}

// ===============================
// DONUT (GROCERY)
// ===============================
function drawDonut(currentQty, historicalQty) {
    destroyChart(donutChart);
    donutChart = new Chart(
        document.getElementById("netQtyChart"),
        {
            type: "doughnut",
            data: {
                labels: ["Current Upload", "Model History"],
                datasets: [{
                    data: [currentQty, historicalQty],
                    backgroundColor: ["#00e676", "#455a64"]
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "75%",
                plugins: { legend: { display: false } }
            }
        }
    );
}

function renderDemandPredictionTable(rows) {
    const tbody = document.querySelector("#demandPredictionTable tbody");
    tbody.innerHTML = "";

    const UNITS_PER_CASE = 12;

    const CATEGORY_ORDER = ["Cat-1", "Cat-2", "Cat-3", "Cat-4", "Liq", "Cat-6"];

    CATEGORY_ORDER.forEach(category => {

        const categoryRows = rows.filter(r => r.category === category);
        if (!categoryRows.length) return;

        // Category header
        const catRow = document.createElement("tr");
        catRow.classList.add("category-row");
        catRow.innerHTML = `
            <td colspan="6" style="
                font-weight: bold;
                background: rgba(0,255,150,0.08);
                color: #9fffd0;
            ">
                ${category === "Liq" ? "Liquor" : category}
            </td>
        `;
        tbody.appendChild(catRow);

        let indexCounter = 1;

        categoryRows.forEach(r => {
            const forecastUnits = Math.round(r.daily_forecast * 30);

            const orderedCase = Math.floor(forecastUnits / UNITS_PER_CASE);
            const orderedUnit = forecastUnits % UNITS_PER_CASE;

            const suppliedCase = Math.floor(r.closing_stock / UNITS_PER_CASE);
            const suppliedUnit = r.closing_stock % UNITS_PER_CASE;

            const tr = document.createElement("tr");
            tr.innerHTML = `
                <td>${indexCounter++}</td>
                <td>${r.item_name.toUpperCase()}</td>
                <td>${orderedCase}</td>
                <td>${orderedUnit}</td>
                <td>${suppliedCase}</td>
                <td>${suppliedUnit}</td>
            `;
            tbody.appendChild(tr);
        });
    });
}

// ===============================
// FORECAST (GROCERY)
// ===============================
function drawForecast(labels, values) {
    destroyChart(forecastChart);

    const canvas = document.getElementById("forecastChart");

    canvas.height = 800;

    forecastChart = new Chart(canvas, {
        type: "bar",
        data: {
            labels,
            datasets: [{
                label: "Next 30 Days Qty",
                data: values,
                backgroundColor: "#42a5f5",
                barThickness: 16
            }]
        },
        options: {
           
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                y: {
                    ticks: {
                        autoSkip: false,  
                        font: { size: 10 }
                    }
                },
                x: {
                    ticks: {
                        font: { size: 10 }
                    }
                }
            },
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: ctx => ` ${ctx.raw} units`
                    }
                }
            }
        }
    });
}

// ===============================
// PURCHASE TABLES
// ===============================
function renderGroceryPurchaseTable(rows) {
    const tbody = document.querySelector("#groceryPurchaseTable tbody");
    tbody.innerHTML = "";

    const CATEGORY_ORDER = ["Cat-1", "Cat-2", "Cat-3", "Cat-4", "Liq", "Cat-6"];

    CATEGORY_ORDER.forEach(category => {
        const categoryRows = rows.filter(r => r.category === category);
        if (!categoryRows.length) return;

        // 🔹 CATEGORY HEADER (CENTERED)
        const catRow = document.createElement("tr");
        catRow.classList.add("category-row");
        catRow.innerHTML = `
            <td colspan="9">
                ${category === "Liq" ? "Liquor" : category}
            </td>
        `;
        tbody.appendChild(catRow);

        // 🔹 SERIAL NUMBER RESET PER CATEGORY
        let sNo = 1;

        categoryRows.forEach(r => {
            const tr = document.createElement("tr");
            tr.innerHTML = `
                <td>${sNo++}</td>
                <td>${r.item_name}</td>
                <td>${r.movement}</td>
                <td>${r.daily_forecast.toFixed(2)}</td>
                <td>${r.target_stock_days}</td>
                <td>${r.closing_stock}</td>
                <td>${r.target_stock_qty}</td>
                <td style="color:${r.demand_qty > 0 ? '#ff5252' : '#00e676'}">
                    ${r.demand_qty}
                </td>
                <td style="color:#00e676">
                    ₹${r.value.toLocaleString()}
                </td>
            `;
            tbody.appendChild(tr);
        });
    });
}
function renderLiquorPurchaseTable(rows) {
    const tbody = document.querySelector("#liquorPurchaseTable tbody");
    tbody.innerHTML = "";

    if (!rows.length) return;

    // 🔹 CATEGORY HEADER
    const catRow = document.createElement("tr");
    catRow.classList.add("category-row");
    catRow.innerHTML = `<td colspan="5">Liquor</td>`;
    tbody.appendChild(catRow);

    let sNo = 1;

    rows.forEach(r => {
        const daysCover =
            r.daily_forecast > 0
                ? (r.closing_stock / r.daily_forecast).toFixed(1)
                : "∞";

        const action =
            daysCover < 3 ? "ORDER NOW" :
                daysCover < 7 ? "REORDER SOON" : "OK";

        const tr = document.createElement("tr");
        tr.innerHTML = `
            <td>${sNo++}</td>
            <td>${r.item_name}</td>
            <td>${r.daily_forecast.toFixed(1)}</td>
            <td>${r.closing_stock}</td>
            <td>${daysCover}</td>
            <td>${action}</td>
        `;
        tbody.appendChild(tr);
    });
}

function exportPDF() {

    if (!document.getElementById("actualForecastChart")) {
        alert("Charts not ready yet");
        return;
    }
}
function exportPDF() {

    const charts = [
        "groceryFastMovingChart",
        "profitChart",
        "categoryChart",
        "forecastChart",
        "actualForecastChart",
        "salesTrendChart"
    ];

    const images = {};

    charts.forEach(id => {
        const canvas = document.getElementById(id);
        if (canvas) {
            images[id] = canvas.toDataURL("image/png");
        }
    });

    fetch("/export/pdf", {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify({ images })
    })
        .then(response => {
            if (!response.ok) {
                throw new Error("PDF generation failed");
            }
            return response.blob();
        })
        .then(blob => {
     
            const url = window.URL.createObjectURL(blob);

            const a = document.createElement("a");
            a.href = url;
            a.download = "Daily_Sales_Dashboard.pdf";

            document.body.appendChild(a);  
            a.click();

            document.body.removeChild(a);
            window.URL.revokeObjectURL(url);
        })
        .catch(err => {
            console.error(err);
            alert("PDF export failed");
        });
}

function exportExcel() {
    fetch("/export/excel")
        .then(res => res.json())
        .then(data => {
            if (data.error) {
                alert(data.error);
                return;
            }
            alert("Excel exported successfully:\n" + data.file);
        })
        .catch(err => {
            console.error(err);
            alert("Excel export failed");
        });
}
