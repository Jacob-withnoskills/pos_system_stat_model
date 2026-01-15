let fastChart, profitChart, categoryChart, donutChart, forecastChart;
let IS_LIQUOR = false;

// ===============================
// TAB SWITCHING
// ===============================
function switchTab(type) {
    const groceryTab = document.getElementById("groceryTab");
    const liquorTab = document.getElementById("liquorTab");

    const tabGroceryBtn = document.getElementById("tab-grocery");
    const tabLiquorBtn = document.getElementById("tab-liquor");

    if (type === "liquor") {
        groceryTab.classList.remove("active");
        liquorTab.classList.add("active");

        tabGroceryBtn.classList.remove("active");
        tabLiquorBtn.classList.add("active");
    } else {
        liquorTab.classList.remove("active");
        groceryTab.classList.add("active");

        tabLiquorBtn.classList.remove("active");
        tabGroceryBtn.classList.add("active");
    }
}

// ===============================
// FILE UPLOAD
// ===============================
function uploadFiles() {
    const files = document.getElementById("files").files;
    if (!files.length) {
        alert("Select files first");
        return;
    }

    const fd = new FormData();
    for (let f of files) fd.append("files", f);

    fetch("/upload", {
        method: "POST",
        body: fd
    })
        .then(res => res.json())
        .then(updateDashboard)
        .catch(err => {
            console.error(err);
            alert("Upload failed. Check console.");
        });
}

// ===============================
// UPDATE DASHBOARD
// ===============================
function updateDashboard(data) {

    IS_LIQUOR = data.is_liquor === true;

    // 🔥 AUTO TAB SWITCH
    if (IS_LIQUOR) {
        switchTab("liquor");
    } else {
        switchTab("grocery");
    }

    // ===============================
    // KPI
    // ===============================
    document.getElementById("totalQty").innerText = data.kpi.qty;
    document.getElementById("revenue").innerText = "₹" + data.kpi.revenue;
    document.getElementById("profit").innerText = "₹" + data.kpi.profit;

    // ===============================
    // ACTIONS
    // ===============================
    document.getElementById("immediate").innerText =
        "🔥 IMMEDIATE: " + data.actions.immediate;

    document.getElementById("promote").innerText =
        "💰 PROMOTE: " + data.actions.promote;

    document.getElementById("reduce").innerText =
        "📦 REDUCE: " + data.actions.reduce;

    document.getElementById("forecast").innerText =
        "🎯 FORECAST: " + data.actions.forecast;

    // ===============================
    // CHARTS
    // ===============================
    drawFastMoving(data.fast_items.labels, data.fast_items.values);
    drawProfit(data.profit_items.labels, data.profit_items.values);
    drawCategory(
        data.movement_breakdown.labels,
        data.movement_breakdown.values
    );

    // ===============================
    // DONUT
    // ===============================
    drawDonut(data.kpi.qty, 0);

    // ===============================
    // FORECAST
    // ===============================
    if (data.forecast_30d) {
        drawForecast(
            data.forecast_30d.labels,
            data.forecast_30d.values
        );
    }

    // ===============================
    // PURCHASE TABLE
    // ===============================
    if (data.purchase_table) {
        renderPurchaseTable(data.purchase_table);
    }

    // ===============================
    // DATA ANALYSED INFO
    // ===============================
    if (data.analysis_info) {
        document.getElementById("daysAnalysed").innerText =
            data.analysis_info.days_analysed;

        document.getElementById("filesUploaded").innerText =
            data.analysis_info.files_uploaded;

        document.getElementById("recordsAnalysed").innerText =
            data.analysis_info.records_analysed;

        document.getElementById("dataScope").innerText =
            data.analysis_info.data_scope;
    }
}

// ===============================
// FAST MOVERS
// ===============================
function drawFastMoving(labels, values) {
    if (fastChart) fastChart.destroy();

    fastChart = new Chart(document.getElementById("fastMovingChart"), {
        type: "bar",
        data: {
            labels,
            datasets: [{
                data: values,
                backgroundColor: "#00e676"
            }]
        },
        options: {
            plugins: { legend: { display: false } }
        }
    });
}

// ===============================
// PROFIT
// ===============================
function drawProfit(labels, values) {
    if (profitChart) profitChart.destroy();

    profitChart = new Chart(document.getElementById("profitChart"), {
        type: "bar",
        data: {
            labels,
            datasets: [{
                data: values,
                backgroundColor: "#ffc107"
            }]
        },
        options: {
            plugins: { legend: { display: false } }
        }
    });
}

// ===============================
// FAST / NORMAL / SLOW
// ===============================
function drawCategory(labels, values) {
    if (categoryChart) categoryChart.destroy();

    categoryChart = new Chart(document.getElementById("categoryChart"), {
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
        }
    });
}

// ===============================
// DONUT
// ===============================
function drawDonut(currentQty, historicalQty) {
    if (donutChart) donutChart.destroy();

    donutChart = new Chart(document.getElementById("netQtyChart"), {
        type: "doughnut",
        data: {
            labels: ["Current Upload", "Model History"],
            datasets: [{
                data: [currentQty, historicalQty],
                backgroundColor: ["#00e676", "#455a64"],
                borderWidth: 2
            }]
        },
        options: {
            cutout: "75%",
            plugins: { legend: { display: false } }
        }
    });
}

// ===============================
// FORECAST
// ===============================
function drawForecast(labels, values) {
    if (forecastChart) forecastChart.destroy();

    forecastChart = new Chart(document.getElementById("forecastChart"), {
        type: "bar",
        data: {
            labels,
            datasets: [{
                label: "Next 30 Days Qty",
                data: values,
                backgroundColor: "#42a5f5"
            }]
        },
        options: {
            plugins: { legend: { display: false } }
        }
    });
}

// ===============================
// PURCHASE TABLE
// ===============================
function renderPurchaseTable(rows) {
    const tbody = document.querySelector("#purchaseTable tbody");
    const theadRow = document.querySelector("#purchaseTable thead tr");

    tbody.innerHTML = "";
    theadRow.innerHTML = "";

    if (!IS_LIQUOR) {
        theadRow.innerHTML += `<th>Category</th>`;
    }

    theadRow.innerHTML += `
        <th>Item</th>
        <th>Movement</th>
        <th>Daily Forecast</th>
        <th>Target Days</th>
        <th>Current Stock</th>
        <th>Target Qty</th>
        <th>Demand Qty</th>
        <th>Value</th>
    `;

    rows.forEach(r => {
        const demandQty = Number(r.demand_qty || 0);
        const value = Number(r.value || 0);

        let html = "";

        if (!IS_LIQUOR) {
            html += `<td>${r.category || "-"}</td>`;
        }

        html += `
            <td>${r.item_name}</td>
            <td class="movement-${r.movement.toLowerCase()}">${r.movement}</td>
            <td>${Number(r.daily_forecast).toFixed(2)}</td>
            <td>${r.target_stock_days}</td>
            <td>${r.closing_stock}</td>
            <td>${r.target_stock_qty}</td>
            <td style="color:${demandQty > 0 ? '#ff5252' : '#00e676'}">${demandQty}</td>
            <td style="color:#00e676;font-weight:600">₹${value.toLocaleString()}</td>
        `;

        const tr = document.createElement("tr");
        tr.innerHTML = html;
        tbody.appendChild(tr);
    });
}
