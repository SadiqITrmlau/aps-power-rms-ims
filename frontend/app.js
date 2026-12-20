/* APS Power RMS + IMS Control Tower Dashboard
 * Connects live to FastAPI (/api/v1/*) when running, or automatically falls back
 * to the sanitized local snapshot (demo_data.js) for instant offline preview.
 */
(function () {
  const API_BASE = window.location.protocol.startsWith("http") && window.location.port === "8000"
    ? "/api/v1"
    : "http://127.0.0.1:8000/api/v1";

  const state = {
    mode: "demo",
    token: null,
    user: { username: "admin", role: "SUPER_ADMIN", district_scope: null },
    summary: null,
    fsn: null,
    pos: [],
    challans: [],
    vendorsScorecard: [],
    tenderCosts: [],
    sites: [],
    tickets: [],
    ledger: [],
    ref: { vendors: [], tenders: [], locations: [], skus: [], sites: [] },
    ooorja: null,
    fsnFilter: "ALL",
    instFilter: "ALL",
    search: "",
  };

  function toast(msg, kind = "ok") {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.className = `toast ${kind}`;
    clearTimeout(window.__apsToastTimer);
    window.__apsToastTimer = setTimeout(() => { el.className = "toast hidden"; }, 3600);
  }

  function openModal(title, html, onReady) {
    document.getElementById("modal-title").textContent = title;
    const body = document.getElementById("modal-body");
    body.innerHTML = html;
    document.getElementById("modal-backdrop").classList.remove("hidden");
    if (onReady) onReady(body);
  }

  function closeModal() {
    document.getElementById("modal-backdrop").classList.add("hidden");
  }

  const fmtINR = (n) => "₹" + Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 0 });
  const fmtNum = (n) => Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 1 });
  const fmtLakh = (n) => "₹" + (Number(n || 0) / 100000).toFixed(2) + "L";

  function authHeaders() {
    return state.token ? { Authorization: `Bearer ${state.token}` } : {};
  }

  function scopedSites(list) {
    if (state.user.role === "DISTRICT_COORD" && state.user.district_scope) {
      const allowed = state.user.district_scope.split(",").map((x) => x.trim().toLowerCase());
      return list.filter((s) => allowed.includes(String(s.district || "").toLowerCase()));
    }
    return list;
  }

  async function tryLiveAPI() {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 1600);
    const hdrs = authHeaders();
    try {
      const res = await fetch(`${API_BASE}/dashboard/summary`, { signal: controller.signal, headers: hdrs });
      clearTimeout(timer);
      if (!res.ok) throw new Error("not ok");
      const [summary, fsn, pos, challans, sites, tickets, ooorja, ledger, ref, vendorsScorecard, tenderCosts] = await Promise.all([
        res.json(),
        fetch(`${API_BASE}/analytics/fsn`, { headers: hdrs }).then((r) => r.json()),
        fetch(`${API_BASE}/purchase-orders`, { headers: hdrs }).then((r) => r.json()),
        fetch(`${API_BASE}/challans`, { headers: hdrs }).then((r) => r.json()),
        fetch(`${API_BASE}/sites`, { headers: hdrs }).then((r) => r.json()),
        fetch(`${API_BASE}/tickets`, { headers: hdrs }).then((r) => r.json()),
        fetch(`${API_BASE}/integrations/ooorja/status`, { headers: hdrs }).then((r) => r.json()),
        fetch(`${API_BASE}/inventory/ledger?limit=30`, { headers: hdrs }).then((r) => r.json()),
        fetch(`${API_BASE}/reference-data`, { headers: hdrs }).then((r) => r.json()),
        fetch(`${API_BASE}/analytics/vendor-scorecard`, { headers: hdrs }).then((r) => r.json()),
        fetch(`${API_BASE}/analytics/tender-costs`, { headers: hdrs }).then((r) => r.json()),
      ]);
      Object.assign(state, { mode: "live", summary, fsn, pos, challans, sites, tickets, ooorja, ledger, ref, vendorsScorecard, tenderCosts });
      return true;
    } catch (_e) {
      clearTimeout(timer);
      return false;
    }
  }

  function loadSnapshot() {
    const d = window.APS_DEMO_DATA;
    if (!d) return false;
    Object.assign(state, {
      mode: "demo",
      summary: d.summary,
      fsn: d.fsn,
      pos: d.pos,
      challans: d.challans,
      sites: d.sites,
      tickets: d.tickets,
      ooorja: d.ooorja,
      ledger: d.ledger || [],
      vendorsScorecard: d.vendors_scorecard || [],
      tenderCosts: d.tender_costs || [],
      ref: d.ref || { vendors: [], tenders: [], locations: [], skus: [], sites: [] },
    });
    return true;
  }

  function setModeBadge() {
    const pill = document.getElementById("mode-pill");
    if (state.mode === "live") {
      pill.textContent = "Live FastAPI Connected";
      pill.className = "mode-pill live";
    } else {
      pill.textContent = "Sanitized Demo Snapshot";
      pill.className = "mode-pill demo";
    }
  }

  function matchesSearch(...vals) {
    if (!state.search) return true;
    const q = state.search.toLowerCase();
    return vals.some((v) => String(v || "").toLowerCase().includes(q));
  }

  function badgeForFSN(c) {
    if (c === "F") return `<span class="badge badge-emerald">Fast (F)</span>`;
    if (c === "S") return `<span class="badge badge-amber">Slow (S)</span>`;
    return `<span class="badge badge-red">Non-Moving (N)</span>`;
  }

  function renderKPIs(elId, cards) {
    document.getElementById(elId).innerHTML = cards
      .map(
        (c) => `<div class="kpi ${c.tone || ""}">
          <div class="kpi-label">${c.label}</div>
          <div class="kpi-value">${c.value}</div>
          <div class="kpi-sub">${c.sub || ""}</div>
        </div>`
      )
      .join("");
  }

  function renderAreaChart(elId, points) {
    const el = document.getElementById(elId);
    if (!points || !points.length) {
      el.innerHTML = `<p class="muted">No telemetry data available.</p>`;
      return;
    }
    const w = 520, h = 210, padL = 46, padR = 14, padT = 16, padB = 28;
    const maxV = Math.max(...points.map((p) => p.generation_kwh)) * 1.15 || 1;
    const minV = Math.min(...points.map((p) => p.generation_kwh)) * 0.7;
    const x = (i) => padL + (i / Math.max(1, points.length - 1)) * (w - padL - padR);
    const y = (v) => padT + (1 - (v - minV) / Math.max(1, maxV - minV)) * (h - padT - padB);
    const linePath = points.map((p, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(p.generation_kwh).toFixed(1)}`).join(" ");
    const areaPath = `${linePath} L${x(points.length - 1).toFixed(1)},${h - padB} L${x(0).toFixed(1)},${h - padB} Z`;
    const grid = [0, 0.5, 1].map((t) => {
      const val = minV + t * (maxV - minV);
      const yy = y(val).toFixed(1);
      return `<line x1="${padL}" y1="${yy}" x2="${w - padR}" y2="${yy}" stroke="#e2e8f0" stroke-dasharray="3,3"/>
              <text x="${padL - 6}" y="${+yy + 4}" text-anchor="end" font-size="10" fill="#64748b">${Math.round(val)}</text>`;
    }).join("");
    const labels = points.map((p, i) => (i % 3 === 0 || i === points.length - 1)
      ? `<text x="${x(i).toFixed(1)}" y="${h - 8}" text-anchor="middle" font-size="10" fill="#64748b">${p.date.slice(5)}</text>`
      : "").join("");
    const dots = points.map((p, i) =>
      `<circle cx="${x(i).toFixed(1)}" cy="${y(p.generation_kwh).toFixed(1)}" r="3.2" fill="#d97706"><title>${p.date}: ${fmtNum(p.generation_kwh)} kWh</title></circle>`
    ).join("");
    el.innerHTML = `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}">
      <defs>
        <linearGradient id="genGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#f59e0b" stop-opacity="0.35"/>
          <stop offset="100%" stop-color="#f59e0b" stop-opacity="0.02"/>
        </linearGradient>
      </defs>
      ${grid}
      <path d="${areaPath}" fill="url(#genGrad)"/>
      <path d="${linePath}" fill="none" stroke="#d97706" stroke-width="2.5" stroke-linecap="round"/>
      ${dots}${labels}
    </svg>`;
  }

  function renderDonut(elId, counts) {
    const total = Math.max(1, (counts.F || 0) + (counts.S || 0) + (counts.N || 0));
    const r = 64, cx = 86, cy = 86, circ = 2 * Math.PI * r;
    const segs = [
      { label: "Fast Moving (F)", val: counts.F || 0, color: "#10b981" },
      { label: "Slow Moving (S)", val: counts.S || 0, color: "#f59e0b" },
      { label: "Non-Moving (N)", val: counts.N || 0, color: "#ef4444" },
    ];
    let offset = 0;
    const arcs = segs.map((s) => {
      const len = (s.val / total) * circ;
      const el = `<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="${s.color}" stroke-width="24"
        stroke-dasharray="${len.toFixed(1)} ${circ.toFixed(1)}" stroke-dashoffset="${(-offset).toFixed(1)}"
        transform="rotate(-90 ${cx} ${cy})"/>`;
      offset += len;
      return el;
    }).join("");
    const legend = segs.map((s) =>
      `<div class="donut-row"><span class="swatch" style="background:${s.color}"></span>
        <span><strong>${s.label}</strong>: ${s.val} SKUs (${Math.round((s.val / total) * 100)}%)</span></div>`
    ).join("");
    document.getElementById(elId).innerHTML = `
      <svg width="172" height="172" viewBox="0 0 172 172">
        ${arcs}
        <text x="${cx}" y="${cy - 4}" text-anchor="middle" font-size="22" font-weight="800" fill="#0f172a">${total}</text>
        <text x="${cx}" y="${cy + 14}" text-anchor="middle" font-size="11" fill="#64748b">Active SKUs</text>
      </svg>
      <div class="donut-legend">${legend}</div>`;
  }

  function renderBars(elId, rows, labelKey, valKey, suffix) {
    const maxV = Math.max(...rows.map((r) => r[valKey]), 1);
    document.getElementById(elId).innerHTML = rows.map((r) =>
      `<div class="bar-row">
        <div>${r[labelKey]}</div>
        <div class="bar-track"><div class="bar-fill" style="width:${Math.max(4, (r[valKey] / maxV) * 100).toFixed(1)}%"></div></div>
        <div class="bar-val">${suffix === "INR" ? fmtLakh(r[valKey]) : fmtNum(r[valKey]) + " " + (suffix || "")}</div>
      </div>`
    ).join("");
  }

  function renderOverview() {
    const s = state.summary;
    renderKPIs("overview-kpis", [
      { label: "Total Solar Capacity", value: `${fmtNum(s.fleet.total_capacity_kwp)} kWp`, sub: `${s.fleet.total_sites} public sites (${s.fleet.connectivity.ONLINE} online)` },
      { label: "30-Day Generation", value: `${fmtNum(s.fleet.generation_30d_kwh)} kWh`, sub: `Avg CUF: ${s.fleet.avg_cuf_pct}%`, tone: "ok" },
      { label: "Fleet Uptime (Excl. Grid)", value: `${s.fleet.uptime_pct}%`, sub: `${s.maintenance.open_tickets} open tickets · MTTR ${s.maintenance.avg_mttr_hours}h`, tone: s.fleet.uptime_pct >= 97 ? "ok" : "warn" },
      { label: "Inventory Value", value: fmtLakh(s.inventory.total_stock_value_inr), sub: `Dead stock: ${fmtLakh(s.inventory.dead_stock_value_inr)} (${s.inventory.dead_stock_pct}%)`, tone: "warn" },
      { label: "Pending PO Value", value: fmtLakh(s.procurement.pending_po_value_inr), sub: `${s.procurement.overdue_pos} overdue PO(s)`, tone: s.procurement.overdue_pos ? "danger" : "" },
      { label: "Material in Motion", value: `${s.motion.open_challans} Challans`, sub: `${s.motion.delayed_challans} delayed > 7 days`, tone: s.motion.delayed_challans ? "danger" : "" },
    ]);
    renderAreaChart("gen-chart", s.fleet.daily_trend);
    renderDonut("fsn-donut", s.inventory.fsn_counts);
    renderBars("district-bars", s.districts.slice(0, 8), "district", "generation_30d_kwh", "kWh");

    const queue = [];
    if (s.inventory.reorder_alert_count > 0) queue.push({ title: `${s.inventory.reorder_alert_count} Fast/Slow SKU(s) Below Reorder Point`, meta: "Trigger draft Purchase Orders before stockouts", badge: "badge-amber", tag: "IMS" });
    if (s.motion.delayed_challans > 0) queue.push({ title: `${s.motion.delayed_challans} Delivery Challan(s) Stuck In-Transit > 7d`, meta: "Verify receipt with District Hub Coordinators", badge: "badge-red", tag: "TRANSIT" });
    if (s.procurement.overdue_pos > 0) queue.push({ title: `${s.procurement.overdue_pos} Overdue Purchase Order(s)`, meta: `Pending value ${fmtLakh(s.procurement.pending_po_value_inr)}`, badge: "badge-red", tag: "PO" });
    if (s.maintenance.critical_open > 0) queue.push({ title: `${s.maintenance.critical_open} Critical Inverter Fault Ticket(s) Open`, meta: "Check O&M dispatch & warranty serial swap", badge: "badge-red", tag: "RMS" });
    if (s.fleet.connectivity.OFFLINE > 0) queue.push({ title: `${s.fleet.connectivity.OFFLINE} Site Logger(s) Offline`, meta: "Inspect SIM validity / Ooorja 4G gateway power", badge: "badge-indigo", tag: "SIM" });

    document.getElementById("action-queue").innerHTML = queue.map((q) =>
      `<div class="queue-item">
        <div><div class="queue-title">${q.title}</div><div class="queue-meta">${q.meta}</div></div>
        <span class="badge ${q.badge}">${q.tag}</span>
      </div>`
    ).join("");
  }

  function renderFSN() {
    const f = state.fsn;
    renderKPIs("fsn-kpis", [
      { label: "Total Active SKUs", value: f.total_skus, sub: `Total value ${fmtLakh(f.total_stock_value_inr)}` },
      { label: "Fast-Moving (F)", value: f.fsn_counts.F, sub: "Active in last 90 days", tone: "ok" },
      { label: "Slow-Moving (S)", value: f.fsn_counts.S, sub: "Moved in 91–180 days", tone: "warn" },
      { label: "Non-Moving / Dead (N)", value: f.fsn_counts.N, sub: `${fmtLakh(f.dead_stock_value_inr)} excl. Vital spares`, tone: "danger" },
      { label: "Reorder Alerts", value: f.reorder_alert_count, sub: "Net avail <= ROP", tone: f.reorder_alert_count ? "danger" : "ok" },
    ]);

    const m = f.matrix;
    const rows = ["F", "S", "N"].map((fv) => {
      const cells = ["A", "B", "C"].map((av) => {
        const c = m[fv][av];
        const cls = fv === "N" && c.stock_value_inr > 0 ? "hot" : fv === "F" && av === "A" ? "good" : c.count > 0 ? "mid" : "";
        return `<td class="matrix-cell ${cls}"><div class="matrix-count">${c.count}</div><div class="matrix-val">${fmtLakh(c.stock_value_inr)}</div></td>`;
      }).join("");
      return `<tr><th>${fv === "F" ? "Fast (F)" : fv === "S" ? "Slow (S)" : "Non-Mov (N)"}</th>${cells}</tr>`;
    }).join("");
    document.getElementById("fsn-matrix").innerHTML = `<table class="matrix-table"><thead><tr><th></th><th>A (Top 70% Val)</th><th>B (Next 20%)</th><th>C (Bottom 10%)</th></tr></thead><tbody>${rows}</tbody></table>`;

    const agingRows = Object.entries(f.aging_summary).map(([k, v]) => ({ bucket: k, val: v.stock_value_inr }));
    renderBars("aging-bars", agingRows, "bucket", "val", "INR");

    const filtered = f.items.filter((item) => {
      if (state.fsnFilter === "REORDER" && !item.needs_reorder) return false;
      if (["F", "S", "N"].includes(state.fsnFilter) && item.fsn_class !== state.fsnFilter) return false;
      return matchesSearch(item.sku_code, item.name, item.category, item.action_tag);
    });
    document.getElementById("fsn-table").innerHTML = `
      <thead><tr>
        <th>SKU</th><th>Item Name</th><th>FSN</th><th>ABC / VED</th><th>On-Hand</th>
        <th>Stock Value</th><th>90d Issued</th><th>ROP</th><th>Pending PO</th><th>Suggested PO</th><th>Status / Action</th>
      </tr></thead>
      <tbody>${filtered.map((i) => `<tr>
        <td><strong>${i.sku_code}</strong></td>
        <td>${i.name}<div class="muted">${i.category} · ${i.tracking_mode}</div></td>
        <td>${badgeForFSN(i.fsn_class)}</td>
        <td><span class="badge badge-slate">${i.abc_class} · ${i.ved_class[0]}</span></td>
        <td>${fmtNum(i.on_hand_qty)} ${i.uom}</td>
        <td>${fmtINR(i.stock_value_inr)}</td>
        <td>${fmtNum(i.qty_90d)}</td>
        <td>${fmtNum(i.rop_qty)}</td>
        <td>${fmtNum(i.pending_po_qty)}</td>
        <td>${i.suggested_po_qty > 0 ? `<strong style="color:#dc2626">${fmtNum(i.suggested_po_qty)}</strong>` : "—"}</td>
        <td><span class="badge ${i.action_tag.includes("Reorder") || i.action_tag.includes("Dead") ? "badge-red" : i.action_tag.includes("Insurance") ? "badge-indigo" : "badge-emerald"}">${i.action_tag}</span></td>
      </tr>`).join("")}</tbody>`;

    const led = (state.ledger || []).filter((l) => matchesSearch(l.sku_code, l.txn_type, l.ref_doc_id, l.location));
    document.getElementById("ledger-table").innerHTML = `
      <thead><tr><th>Time</th><th>Type</th><th>SKU</th><th>Location</th><th>Qty Delta</th><th>Ref Doc</th><th>Actor</th></tr></thead>
      <tbody>${led.length ? led.map((l) => `<tr>
        <td class="muted">${String(l.occurred_at || "").slice(0, 16).replace("T", " ")}</td>
        <td><span class="badge badge-slate">${l.txn_type}</span></td>
        <td><strong>${l.sku_code}</strong></td>
        <td>${l.location}</td>
        <td><strong style="color:${l.qty_delta >= 0 ? "#059669" : "#dc2626"}">${l.qty_delta >= 0 ? "+" : ""}${l.qty_delta}</strong></td>
        <td><code>${l.ref_doc_id || "—"}</code></td>
        <td class="muted">${l.performed_by || "SYSTEM"}</td>
      </tr>`).join("") : `<tr><td colspan="7" class="muted">No ledger movements recorded yet.</td></tr>`}</tbody>`;
  }

  function renderPOs() {
    const pos = state.pos.filter((p) => matchesSearch(p.po_number, p.vendor_name, p.status));
    const totVal = state.pos.reduce((a, p) => a + p.order_value_inr, 0);
    const overdue = state.pos.filter((p) => p.days_overdue > 0).length;
    const penQty = state.pos.reduce((a, p) => a + p.total_pending_qty, 0);
    renderKPIs("po-kpis", [
      { label: "Total POs", value: state.pos.length, sub: `Total value ${fmtLakh(totVal)}` },
      { label: "Pending Qty", value: fmtNum(penQty), sub: "Ordered minus Accepted GRNs", tone: penQty > 0 ? "warn" : "ok" },
      { label: "Overdue POs", value: overdue, sub: "Past expected delivery date", tone: overdue > 0 ? "danger" : "ok" },
    ]);
    document.getElementById("po-table").innerHTML = `
      <thead><tr>
        <th>PO Number</th><th>Vendor</th><th>Order Date</th><th>ETA</th><th>Ordered</th>
        <th>Accepted</th><th>Rejected</th><th>Pending</th><th>Fulfilled</th><th>Value</th><th>Status</th><th>Action</th>
      </tr></thead>
      <tbody>${pos.map((p) => {
        const canGrn = p.status === "ISSUED" || p.status === "PARTIALLY_RECEIVED";
        return `<tr>
        <td><strong>${p.po_number}</strong></td>
        <td>${p.vendor_name}</td>
        <td>${p.order_date}</td>
        <td>${p.expected_delivery_date || "—"}${p.days_overdue > 0 ? ` <span class="badge badge-red">${p.days_overdue}d late</span>` : ""}</td>
        <td>${fmtNum(p.total_ordered_qty)}</td>
        <td>${fmtNum(p.total_accepted_qty)}</td>
        <td>${p.total_rejected_qty > 0 ? `<strong style="color:#dc2626">${p.total_rejected_qty}</strong>` : "0"}</td>
        <td><strong>${fmtNum(p.total_pending_qty)}</strong></td>
        <td><div class="progress"><span style="width:${p.fulfilled_pct}%"></span></div>${p.fulfilled_pct}%</td>
        <td>${fmtLakh(p.order_value_inr)}</td>
        <td><span class="badge ${p.status === "FULLY_RECEIVED" ? "badge-emerald" : p.status === "PARTIALLY_RECEIVED" ? "badge-amber" : "badge-indigo"}">${p.status.replaceAll("_", " ")}</span></td>
        <td>${canGrn ? `<button class="btn btn-secondary btn-xs" data-grn-po="${p.po_number}">Record GRN</button>` : "—"}</td>
      </tr>`; }).join("")}</tbody>`;
    document.querySelectorAll("[data-grn-po]").forEach((btn) => {
      btn.addEventListener("click", () => openGRNModal(btn.dataset.grnPo));
    });

    const vs = state.vendorsScorecard || [];
    document.getElementById("vendor-scorecard-table").innerHTML = `
      <thead><tr><th>Vendor</th><th>POs</th><th>Overdue</th><th>Fill %</th><th>Rej %</th><th>Lead Time</th><th>Tier</th></tr></thead>
      <tbody>${vs.map((v) => `<tr>
        <td><strong>${v.vendor_name}</strong></td>
        <td>${v.total_pos}</td>
        <td>${v.overdue_open_pos > 0 ? `<strong style="color:#dc2626">${v.overdue_open_pos}</strong>` : "0"}</td>
        <td>${v.fill_rate_pct}%</td>
        <td>${v.rejection_rate_pct}%</td>
        <td>${v.avg_lead_time_days != null ? v.avg_lead_time_days + "d" : "—"}</td>
        <td><span class="badge ${v.tier === "PREFERRED" ? "badge-emerald" : v.tier === "WATCHLIST" ? "badge-red" : "badge-amber"}">${v.tier}</span></td>
      </tr>`).join("")}</tbody>`;

    const tc = state.tenderCosts || [];
    document.getElementById("tender-cost-table").innerHTML = `
      <thead><tr><th>Tender</th><th>Sites / kWp</th><th>30d Gen</th><th>PO Committed</th><th>Spares Used</th><th>Cost / kWp</th></tr></thead>
      <tbody>${tc.map((t) => `<tr>
        <td><strong>${t.tender_code}</strong><div class="muted">${t.title}</div></td>
        <td>${t.sites_count} · ${t.installed_kwp} kWp</td>
        <td>${fmtNum(t.generation_30d_kwh)} kWh</td>
        <td>${fmtLakh(t.po_committed_inr)}</td>
        <td>${fmtLakh(t.spare_consumed_inr)}</td>
        <td><strong>${fmtINR(t.cost_per_kwp_inr)}</strong></td>
      </tr>`).join("")}</tbody>`;
  }

  function renderChallans() {
    const ch = state.challans.filter((c) => matchesSearch(c.challan_no, c.to_location, c.vehicle_no, c.status));
    const open = state.challans.filter((c) => c.status !== "CLOSED");
    const valTransit = open.reduce((a, c) => a + c.value_in_transit_inr, 0);
    const delayed = state.challans.filter((c) => c.is_delayed).length;
    renderKPIs("challan-kpis", [
      { label: "Active Dispatches", value: open.length, sub: "In-Transit / Partial / Discrepancy" },
      { label: "Value in Motion", value: fmtLakh(valTransit), sub: "Pending receipt confirmation", tone: "warn" },
      { label: "Delayed > 7 Days", value: delayed, sub: "Requires Coordinator follow-up", tone: delayed ? "danger" : "ok" },
    ]);
    document.getElementById("challan-table").innerHTML = `
      <thead><tr>
        <th>Challan No.</th><th>Route (Origin &rarr; Destination)</th><th>Vehicle / e-Way</th>
        <th>Items</th><th>Days in Transit</th><th>Value in Transit</th><th>Status</th><th>Action</th>
      </tr></thead>
      <tbody>${ch.map((c) => `<tr>
        <td><strong>${c.challan_no}</strong></td>
        <td>${c.from_location} &rarr; <strong>${c.to_location}</strong></td>
        <td>${c.vehicle_no || "—"}<div class="muted">${c.eway_bill_no || ""}</div></td>
        <td>${c.lines.map((l) => `${l.sku_code}: ${l.received_qty}/${l.dispatched_qty}`).join("<br/>")}</td>
        <td>${c.status === "CLOSED" ? "—" : `<strong style="color:${c.is_delayed ? "#dc2626" : "#334155"}">${c.days_in_transit}d</strong>`}</td>
        <td>${fmtINR(c.value_in_transit_inr)}</td>
        <td><span class="badge ${c.status === "CLOSED" ? "badge-emerald" : c.status === "DISCREPANCY" || c.is_delayed ? "badge-red" : "badge-indigo"}">${c.status.replaceAll("_", " ")}</span></td>
        <td>${c.status !== "CLOSED" ? `<button class="btn btn-secondary btn-xs" data-recv-ch="${c.challan_no}">Receive</button> ` : ""}<button class="btn btn-secondary btn-xs" data-print-ch="${c.challan_no}">Slip</button></td>
      </tr>`).join("")}</tbody>`;
    document.querySelectorAll("[data-recv-ch]").forEach((btn) => {
      btn.addEventListener("click", () => openReceiveChallanModal(btn.dataset.recvCh));
    });
    document.querySelectorAll("[data-print-ch]").forEach((btn) => {
      btn.addEventListener("click", () => openPrintChallanSlip(btn.dataset.printCh));
    });
  }

  function openPrintChallanSlip(challanNo) {
    const ch = state.challans.find((c) => c.challan_no === challanNo);
    if (!ch) return;
    // Deterministic crisp SVG code-tag visual representing the Challan gate-pass ID
    const bars = Array.from(ch.challan_no + (ch.vehicle_no || "JH")).map((c, idx) => {
      const code = c.charCodeAt(0);
      const w = (code % 3) + 1.5;
      return `<rect x="${(idx * 9) + 4}" y="4" width="${w}" height="42" fill="#0f172a"/>`;
    }).join("");
    openModal(`Gate Pass / Delivery Challan — ${ch.challan_no}`, `
      <div style="border:1px solid #cbd5e1;border-radius:10px;padding:16px;background:#fff">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;border-bottom:1px solid #e2e8f0;padding-bottom:10px;margin-bottom:12px">
          <div>
            <div style="font-weight:800;font-size:16px;color:#0f172a">APS Power — Ranchi (HO)</div>
            <div class="muted">Material Delivery Challan / Gate Pass (JREDA Ops)</div>
          </div>
          <svg width="160" height="50" viewBox="0 0 160 50">${bars}</svg>
        </div>
        <div class="ooorja-kv" style="margin-bottom:12px">
          <div>Challan No.</div><div><strong>${ch.challan_no}</strong></div>
          <div>Route</div><div>${ch.from_location} &rarr; <strong>${ch.to_location}</strong></div>
          <div>Vehicle / e-Way</div><div>${ch.vehicle_no || "—"} · ${ch.eway_bill_no || "—"}</div>
          <div>Status</div><div>${ch.status} · Transit ${ch.days_in_transit}d</div>
        </div>
        <table style="margin-bottom:12px">
          <thead><tr><th>SKU Code</th><th>Dispatched</th><th>Received</th></tr></thead>
          <tbody>${ch.lines.map((l) => `<tr><td><strong>${l.sku_code}</strong></td><td>${l.dispatched_qty}</td><td>${l.received_qty}</td></tr>`).join("")}</tbody>
        </table>
        <div style="display:flex;justify-content:space-between;font-size:11.5px;color:#64748b;padding-top:16px;border-top:1px dashed #cbd5e1">
          <span>Dispatch Sign (Ranchi Store)</span><span>Driver / Vehicle</span><span>Receiver Sign (District / Site)</span>
        </div>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-secondary btn-sm" id="cancel-modal">Close</button>
        <button type="button" class="btn btn-primary btn-sm" id="print-slip-btn">Print Slip</button>
      </div>`, (body) => {
      body.querySelector("#cancel-modal").onclick = closeModal;
      body.querySelector("#print-slip-btn").onclick = () => window.print();
    });
  }

  function renderRMS() {
    const sites = scopedSites(state.sites).filter((s) => {
      if (state.instFilter !== "ALL" && s.institution_type !== state.instFilter) return false;
      return matchesSearch(s.site_code, s.name, s.district, s.ooorja_device_id);
    });

    // Schematic Jharkhand lat/lng scatter plot
    const w = 480, h = 225, pad = 28;
    const minLat = 22.3, maxLat = 24.7, minLng = 83.8, maxLng = 87.5;
    const sx = (lng) => pad + ((lng - minLng) / (maxLng - minLng)) * (w - pad * 2);
    const sy = (lat) => h - pad - ((lat - minLat) / (maxLat - minLat)) * (h - pad * 2);
    const colorMap = { ONLINE: "#10b981", DELAYED: "#f59e0b", OFFLINE: "#ef4444", MANUAL_SITE: "#6366f1" };
    const dots = state.sites.map((s) => {
      const cx = sx(s.longitude || 85.3).toFixed(1), cy = sy(s.latitude || 23.3).toFixed(1);
      const r = Math.max(4.5, Math.min(11, Math.sqrt(s.capacity_kwp) * 1.9)).toFixed(1);
      return `<circle cx="${cx}" cy="${cy}" r="${r}" fill="${colorMap[s.connectivity_status] || "#64748b"}" fill-opacity="0.85" stroke="#fff" stroke-width="1.2">
        <title>${s.name} (${s.capacity_kwp} kWp) — ${s.connectivity_status} · CUF ${s.cuf_pct}%</title></circle>`;
    }).join("");
    document.getElementById("jh-map").innerHTML = `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}" style="background:#f8fafc;border-radius:10px;border:1px solid #e2e8f0">
      <text x="14" y="18" font-size="10.5" fill="#64748b" font-weight="600">JHARKHAND (22.3°N–24.7°N, 83.8°E–87.5°E) · Marker size = Plant kWp</text>
      ${dots}
    </svg>`;

    const byInst = {};
    state.sites.forEach((s) => { byInst[s.institution_type] = (byInst[s.institution_type] || 0) + s.total_generation_kwh; });
    const instRows = Object.entries(byInst).map(([k, v]) => ({ inst: k.replace("_", " "), kwh: Math.round(v) })).sort((a, b) => b.kwh - a.kwh);
    renderBars("inst-bars", instRows, "inst", "kwh", "kWh");

    document.getElementById("sites-table").innerHTML = `
      <thead><tr>
        <th>Site Code</th><th>Institution</th><th>District</th><th>Type / kWp</th>
        <th>30d Gen</th><th>Sp. Yield</th><th>CUF %</th><th>Uptime %</th><th>Ooorja ID</th><th>Status</th>
      </tr></thead>
      <tbody>${sites.map((s) => `<tr>
        <td><strong>${s.site_code}</strong></td>
        <td>${s.name}</td>
        <td>${s.district}</td>
        <td>${s.plant_type.replace("_", "-")} · ${s.capacity_kwp} kWp</td>
        <td>${fmtNum(s.total_generation_kwh)} kWh</td>
        <td>${s.specific_yield_kwh_kwp_day}</td>
        <td><strong>${s.cuf_pct}%</strong></td>
        <td>${s.uptime_pct}%</td>
        <td><code>${s.ooorja_device_id || "—"}</code></td>
        <td><span class="badge ${s.connectivity_status === "ONLINE" ? "badge-emerald" : s.connectivity_status === "OFFLINE" ? "badge-red" : s.connectivity_status === "DELAYED" ? "badge-amber" : "badge-indigo"}">${s.connectivity_status}</span></td>
      </tr>`).join("")}</tbody>`;
  }

  function renderTicketsAndOoorja() {
    const o = state.ooorja;
    document.getElementById("ooorja-mode-badge").textContent = o.api_configured ? "Live API Active" : "CSV Bridge Ready";
    document.getElementById("ooorja-panel").innerHTML = `
      <div class="ooorja-kv">
        <div>Portal</div><div><a href="${o.portal_url}" target="_blank" rel="noreferrer">${o.portal_url}</a></div>
        <div>Provider</div><div>Resonant Electronics Pvt. Ltd.</div>
        <div>Mapped Devices</div><div><strong>${o.mapped_devices}</strong> loggers linked to APS Site Codes</div>
        <div>Active Mode</div><div><code>${o.active_mode}</code></div>
        <div>Integration Note</div><div class="muted">${o.note}</div>
      </div>`;

    const tks = scopedSites(state.tickets).filter((t) => matchesSearch(t.ticket_no, t.site_code, t.district, t.fault_category, t.description));
    document.getElementById("tickets-table").innerHTML = `
      <thead><tr>
        <th>Ticket</th><th>Site / District</th><th>Severity</th><th>Category / Code</th>
        <th>Assignee</th><th>Age / MTTR</th><th>Warranty</th><th>Status</th><th>Action</th>
      </tr></thead>
      <tbody>${tks.map((t) => `<tr>
        <td><strong>${t.ticket_no}</strong></td>
        <td>${t.site_name}<div class="muted">${t.site_code} · ${t.district}</div></td>
        <td><span class="badge ${t.severity === "CRITICAL" ? "badge-red" : t.severity === "HIGH" ? "badge-amber" : "badge-slate"}">${t.severity}</span></td>
        <td>${t.fault_category}<div class="muted">${t.fault_code || "PM"}</div></td>
        <td>${t.assigned_to || "Unassigned"}</td>
        <td>${t.age_or_mttr_hours}h${t.sla_breached ? ` <span class="badge badge-red">SLA Breach</span>` : ""}</td>
        <td>${t.warranty_eligible ? `<span class="badge badge-indigo">RMA Eligible</span>` : "—"}</td>
        <td><span class="badge ${t.status === "CLOSED" ? "badge-emerald" : t.status === "AWAITING_SPARE" ? "badge-amber" : "badge-red"}">${t.status.replaceAll("_", " ")}</span></td>
        <td>${t.status !== "CLOSED" ? `<button class="btn btn-secondary btn-xs" data-close-tk="${t.ticket_no}">Close</button>` : "—"}</td>
      </tr>`).join("")}</tbody>`;
    document.querySelectorAll("[data-close-tk]").forEach((btn) => {
      btn.addEventListener("click", () => openCloseTicketModal(btn.dataset.closeTk));
    });
  }

  function skuOptions() {
    const list = state.ref.skus.length ? state.ref.skus : state.fsn.items.map((i) => ({ id: i.sku_id, code: i.sku_code, name: i.name, unit_cost_inr: i.unit_cost_inr }));
    return list.map((s) => `<option value="${s.id}" data-rate="${s.unit_cost_inr}">${s.code} — ${s.name}</option>`).join("");
  }

  function openNewPOModal() {
    const vendors = state.ref.vendors.length ? state.ref.vendors : [{ id: 1, name: "Jharkhand Solar Components Pvt. Ltd." }];
    openModal("Create New Purchase Order", `
      <form id="new-po-form">
        <div class="form-grid">
          <div class="form-field full"><label>Vendor</label>
            <select name="vendor_id" required>${vendors.map((v) => `<option value="${v.id}">${v.name}</option>`).join("")}</select>
          </div>
          <div class="form-field"><label>Expected Delivery (ETA)</label><input type="date" name="eta" required /></div>
          <div class="form-field"><label>SKU Item</label><select name="sku_id" required>${skuOptions()}</select></div>
          <div class="form-field"><label>Ordered Qty</label><input type="number" name="ordered_qty" min="1" step="1" value="10" required /></div>
          <div class="form-field"><label>Notes</label><input type="text" name="notes" placeholder="e.g., Lot-1 buffer stock" /></div>
        </div>
        <div class="modal-actions">
          <button type="button" class="btn btn-secondary btn-sm" id="cancel-modal">Cancel</button>
          <button type="submit" class="btn btn-primary btn-sm">Issue PO</button>
        </div>
      </form>`, (body) => {
      body.querySelector("#cancel-modal").onclick = closeModal;
      body.querySelector("#new-po-form").onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const skuSel = e.target.querySelector('[name="sku_id"]');
        const rate = Number(skuSel.options[skuSel.selectedIndex].dataset.rate || 0);
        const qty = Number(fd.get("ordered_qty"));
        if (state.mode === "live") {
          const r = await fetch(`${API_BASE}/purchase-orders`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              vendor_id: Number(fd.get("vendor_id")),
              expected_delivery_date: fd.get("eta"),
              notes: fd.get("notes"),
              items: [{ sku_id: Number(fd.get("sku_id")), ordered_qty: qty }],
            }),
          });
          const data = await r.json();
          if (!r.ok) return toast(data.detail || "PO failed", "error");
          toast(`Created ${data.po_number}`);
          await tryLiveAPI();
        } else {
          const vName = vendors.find((v) => String(v.id) === String(fd.get("vendor_id")))?.name || "Vendor";
          state.pos.unshift({
            po_number: `APS/PO/26-27/0${state.pos.length + 1}`, vendor_name: vName,
            order_date: new Date().toISOString().slice(0, 10), expected_delivery_date: fd.get("eta"),
            status: "ISSUED", total_ordered_qty: qty, total_accepted_qty: 0, total_rejected_qty: 0,
            total_pending_qty: qty, fulfilled_pct: 0, order_value_inr: qty * rate, days_overdue: 0,
          });
          toast("PO added in demo session (start FastAPI to persist)");
        }
        closeModal();
        renderAll();
      };
    });
  }

  function openGRNModal(poNumber) {
    const po = state.pos.find((p) => p.po_number === poNumber);
    if (!po) return;
    const lines = po.lines || [];
    const lineHtml = lines.length
      ? lines.filter((l) => l.pending_qty > 0).map((l) => `
          <div class="form-field"><label>${l.sku_code} (Pending: ${l.pending_qty}) — Accepted</label>
            <input type="number" min="0" max="${l.pending_qty}" value="${l.pending_qty}" data-grn-sku="${l.sku_id}" data-kind="acc" /></div>
          <div class="form-field"><label>Rejected Qty</label>
            <input type="number" min="0" value="0" data-grn-sku="${l.sku_id}" data-kind="rej" /></div>`).join("")
      : `<div class="form-field"><label>Accepted Qty (Max ${po.total_pending_qty})</label><input type="number" id="demo-grn-acc" min="1" max="${po.total_pending_qty}" value="${po.total_pending_qty}" /></div>`;

    openModal(`Record GRN — ${po.po_number}`, `
      <form id="grn-form">
        <div class="form-grid">
          <div class="form-field"><label>Invoice No.</label><input name="invoice_no" placeholder="INV/2026/042" required /></div>
          <div class="form-field"><label>Vehicle No.</label><input name="vehicle_no" placeholder="JH01AB1234" /></div>
          ${lineHtml}
        </div>
        <div class="modal-actions">
          <button type="button" class="btn btn-secondary btn-sm" id="cancel-modal">Cancel</button>
          <button type="submit" class="btn btn-primary btn-sm">Confirm GRN</button>
        </div>
      </form>`, (body) => {
      body.querySelector("#cancel-modal").onclick = closeModal;
      body.querySelector("#grn-form").onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        if (state.mode === "live" && po.id && lines.length) {
          const items = lines.filter((l) => l.pending_qty > 0).map((l) => {
            const acc = Number(body.querySelector(`[data-grn-sku="${l.sku_id}"][data-kind="acc"]`).value || 0);
            const rej = Number(body.querySelector(`[data-grn-sku="${l.sku_id}"][data-kind="rej"]`).value || 0);
            return { sku_id: l.sku_id, received_qty: acc + rej, accepted_qty: acc, rejected_qty: rej };
          }).filter((x) => x.received_qty > 0);
          const r = await fetch(`${API_BASE}/purchase-orders/${po.id}/grn`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ invoice_no: fd.get("invoice_no"), vehicle_no: fd.get("vehicle_no"), items }),
          });
          const data = await r.json();
          if (!r.ok) return toast(data.detail || "GRN blocked", "error");
          toast(`Recorded ${data.grn_number} (${data.po_status})`);
          await tryLiveAPI();
        } else {
          const acc = Number(body.querySelector("#demo-grn-acc")?.value || 0);
          po.total_accepted_qty += acc;
          po.total_pending_qty = Math.max(0, po.total_ordered_qty - po.total_accepted_qty);
          po.fulfilled_pct = Math.round((po.total_accepted_qty / po.total_ordered_qty) * 1000) / 10;
          po.status = po.total_pending_qty === 0 ? "FULLY_RECEIVED" : "PARTIALLY_RECEIVED";
          toast("GRN updated in demo session");
        }
        closeModal();
        renderAll();
      };
    });
  }

  function openDispatchChallanModal() {
    const hubs = (state.ref.locations.length ? state.ref.locations.filter((l) => l.type !== "CENTRAL_WAREHOUSE") : [{ id: 3, name: "Dhanbad District Store Hub" }]);
    openModal("Dispatch Delivery Challan (Ranchi HO)", `
      <form id="new-ch-form">
        <div class="form-grid">
          <div class="form-field full"><label>Destination Hub / Site</label>
            <select name="to_location_id" required>${hubs.map((h) => `<option value="${h.id}">${h.name}</option>`).join("")}</select>
          </div>
          <div class="form-field"><label>SKU to Dispatch</label><select name="sku_id" required>${skuOptions()}</select></div>
          <div class="form-field"><label>Dispatched Qty</label><input type="number" name="qty" min="1" value="2" required /></div>
          <div class="form-field"><label>Vehicle No.</label><input name="vehicle_no" placeholder="JH01CD4490" required /></div>
          <div class="form-field"><label>e-Way Bill No.</label><input name="eway_bill_no" placeholder="EWB99123456" /></div>
        </div>
        <div class="modal-actions">
          <button type="button" class="btn btn-secondary btn-sm" id="cancel-modal">Cancel</button>
          <button type="submit" class="btn btn-primary btn-sm">Dispatch</button>
        </div>
      </form>`, (body) => {
      body.querySelector("#cancel-modal").onclick = closeModal;
      body.querySelector("#new-ch-form").onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        if (state.mode === "live") {
          const r = await fetch(`${API_BASE}/challans`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              to_location_id: Number(fd.get("to_location_id")),
              vehicle_no: fd.get("vehicle_no"), eway_bill_no: fd.get("eway_bill_no"),
              items: [{ sku_id: Number(fd.get("sku_id")), dispatched_qty: Number(fd.get("qty")) }],
            }),
          });
          const data = await r.json();
          if (!r.ok) return toast(data.detail || "Dispatch blocked", "error");
          toast(`Dispatched ${data.challan_no}`);
          await tryLiveAPI();
        } else {
          const dest = hubs.find((h) => String(h.id) === String(fd.get("to_location_id")))?.name || "District Hub";
          const sku = state.fsn.items.find((i) => String(i.sku_id) === String(fd.get("sku_id")));
          const qty = Number(fd.get("qty"));
          state.challans.unshift({
            challan_no: `DC/26/00${state.challans.length + 1}`, from_location: "Ranchi Central Warehouse",
            to_location: dest, vehicle_no: fd.get("vehicle_no"), eway_bill_no: fd.get("eway_bill_no"),
            days_in_transit: 0, is_delayed: false, status: "IN_TRANSIT",
            value_in_transit_inr: qty * (sku?.unit_cost_inr || 0),
            lines: [{ sku_code: sku?.sku_code || "SKU", dispatched_qty: qty, received_qty: 0 }],
          });
          toast("Challan dispatched in demo session");
        }
        closeModal();
        renderAll();
      };
    });
  }

  function openReceiveChallanModal(challanNo) {
    const ch = state.challans.find((c) => c.challan_no === challanNo);
    if (!ch) return;
    openModal(`Confirm Receipt — ${ch.challan_no}`, `
      <form id="recv-ch-form">
        <div class="form-grid">
          <div class="form-field"><label>Received By</label><input name="received_by" value="District Coordinator" required /></div>
          <div class="form-field"><label>Mark Damaged Qty?</label><input type="number" name="damaged" min="0" value="0" /></div>
        </div>
        <p class="muted">Accepts remaining dispatched quantities for: ${ch.lines.map((l) => `${l.sku_code} (${l.received_qty}/${l.dispatched_qty})`).join(", ")}</p>
        <div class="modal-actions">
          <button type="button" class="btn btn-secondary btn-sm" id="cancel-modal">Cancel</button>
          <button type="submit" class="btn btn-primary btn-sm">Confirm Receipt</button>
        </div>
      </form>`, (body) => {
      body.querySelector("#cancel-modal").onclick = closeModal;
      body.querySelector("#recv-ch-form").onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const dmg = Number(fd.get("damaged") || 0);
        if (state.mode === "live" && ch.id) {
          const items = ch.lines.map((l, idx) => ({
            sku_id: l.sku_id,
            received_qty: Math.max(0, l.dispatched_qty - l.received_qty),
            damaged_qty: idx === 0 ? dmg : 0,
          }));
          const r = await fetch(`${API_BASE}/challans/${ch.id}/receive`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ received_by: fd.get("received_by"), items }),
          });
          const data = await r.json();
          if (!r.ok) return toast(data.detail || "Receipt failed", "error");
          toast(`Challan ${data.challan_no}: ${data.status}`);
          await tryLiveAPI();
        } else {
          ch.lines.forEach((l) => { l.received_qty = l.dispatched_qty; });
          ch.status = dmg > 0 ? "DISCREPANCY" : "CLOSED";
          ch.is_delayed = false;
          ch.value_in_transit_inr = dmg > 0 ? ch.value_in_transit_inr : 0;
          toast(`Challan ${ch.challan_no} marked ${ch.status}`);
        }
        closeModal();
        renderAll();
      };
    });
  }

  function openNewTicketModal() {
    openModal("Log Fault Ticket", `
      <form id="new-tk-form">
        <div class="form-grid">
          <div class="form-field full"><label>Site</label>
            <select name="site_code" required>${state.sites.map((s) => `<option value="${s.site_code}">${s.site_code} — ${s.name}</option>`).join("")}</select>
          </div>
          <div class="form-field"><label>Severity</label>
            <select name="severity"><option>CRITICAL</option><option selected>HIGH</option><option>MEDIUM</option><option>LOW</option></select>
          </div>
          <div class="form-field"><label>Category</label>
            <select name="fault_category"><option>INVERTER</option><option>BATTERY</option><option>WIRING</option><option>LOGGER_OFFLINE</option><option>THERMAL</option><option>GRID</option></select>
          </div>
          <div class="form-field"><label>Assigned Technician</label><input name="assigned_to" placeholder="Anil Mahto" /></div>
          <div class="form-field"><label>Fault Code</label><input name="fault_code" placeholder="MAINS RELAY FAILURE" /></div>
          <div class="form-field full"><label>Description</label><textarea name="description" rows="2" required placeholder="Describe fault observed at site"></textarea></div>
        </div>
        <div class="modal-actions">
          <button type="button" class="btn btn-secondary btn-sm" id="cancel-modal">Cancel</button>
          <button type="submit" class="btn btn-primary btn-sm">Create Ticket</button>
        </div>
      </form>`, (body) => {
      body.querySelector("#cancel-modal").onclick = closeModal;
      body.querySelector("#new-tk-form").onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        if (state.mode === "live") {
          const r = await fetch(`${API_BASE}/tickets`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify(Object.fromEntries(fd.entries())),
          });
          const data = await r.json();
          if (!r.ok) return toast(data.detail || "Ticket failed", "error");
          toast(`Created ${data.ticket_no}`);
          await tryLiveAPI();
        } else {
          const site = state.sites.find((s) => s.site_code === fd.get("site_code"));
          state.tickets.unshift({
            ticket_no: `TKT-2026-${110 + state.tickets.length}`, site_code: site.site_code, site_name: site.name,
            district: site.district, severity: fd.get("severity"), fault_category: fd.get("fault_category"),
            fault_code: fd.get("fault_code"), description: fd.get("description"),
            assigned_to: fd.get("assigned_to") || null, age_or_mttr_hours: 0.1,
            sla_breached: false, warranty_eligible: false, status: fd.get("assigned_to") ? "ASSIGNED" : "OPEN",
          });
          toast("Ticket logged in demo session");
        }
        closeModal();
        renderAll();
      };
    });
  }

  function openCloseTicketModal(ticketNo) {
    const tk = state.tickets.find((t) => t.ticket_no === ticketNo);
    if (!tk) return;
    openModal(`Close Ticket — ${tk.ticket_no}`, `
      <form id="close-tk-form">
        <div class="form-grid">
          <div class="form-field full"><label>Root Cause &amp; Resolution</label><textarea name="root_cause" rows="2" required placeholder="e.g., Replaced burnt DC SPD and tested output"></textarea></div>
          <div class="form-field"><label>Spare Consumed (Optional)</label><select name="spare_sku_id"><option value="">None</option>${skuOptions()}</select></div>
          <div class="form-field"><label>Spare Qty</label><input type="number" name="spare_qty" min="0" value="0" /></div>
          <div class="form-field"><label>Removed Serial (RMA)</label><input name="removed_serial" placeholder="Old faulty serial" /></div>
          <div class="form-field"><label>Installed Serial</label><input name="installed_serial" placeholder="New replacement serial" /></div>
        </div>
        <div class="modal-actions">
          <button type="button" class="btn btn-secondary btn-sm" id="cancel-modal">Cancel</button>
          <button type="submit" class="btn btn-primary btn-sm">Close Ticket</button>
        </div>
      </form>`, (body) => {
      body.querySelector("#cancel-modal").onclick = closeModal;
      body.querySelector("#close-tk-form").onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        if (state.mode === "live" && tk.id) {
          const r = await fetch(`${API_BASE}/tickets/${tk.id}/close`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              root_cause: fd.get("root_cause"),
              removed_serial: fd.get("removed_serial") || null,
              installed_serial: fd.get("installed_serial") || null,
              spare_sku_id: fd.get("spare_sku_id") ? Number(fd.get("spare_sku_id")) : null,
              spare_qty: Number(fd.get("spare_qty") || 0),
            }),
          });
          const data = await r.json();
          if (!r.ok) return toast(data.detail || "Close failed", "error");
          toast(`Closed ${data.ticket_no}`);
          await tryLiveAPI();
        } else {
          tk.status = "CLOSED";
          tk.sla_breached = false;
          if (fd.get("removed_serial")) tk.warranty_eligible = true;
          toast(`Closed ${tk.ticket_no} in demo session`);
        }
        closeModal();
        renderAll();
      };
    });
  }

  function openManualMeterModal() {
    openModal("Manual Meter Reading (Offline Site Fallback)", `
      <form id="meter-form">
        <div class="form-grid">
          <div class="form-field full"><label>Site</label>
            <select name="site_code" required>${state.sites.map((s) => `<option value="${s.site_code}">${s.site_code} — ${s.name}</option>`).join("")}</select>
          </div>
          <div class="form-field"><label>Today Generation (kWh)</label><input type="number" step="0.1" min="0" name="energy_today_kwh" required value="32.5" /></div>
          <div class="form-field"><label>Grid Status</label><select name="grid_status"><option>UP</option><option>DOWN</option></select></div>
        </div>
        <div class="modal-actions">
          <button type="button" class="btn btn-secondary btn-sm" id="cancel-modal">Cancel</button>
          <button type="submit" class="btn btn-primary btn-sm">Save Reading</button>
        </div>
      </form>`, (body) => {
      body.querySelector("#cancel-modal").onclick = closeModal;
      body.querySelector("#meter-form").onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        if (state.mode === "live") {
          const r = await fetch(`${API_BASE}/rms/manual`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              site_code: fd.get("site_code"),
              energy_today_kwh: Number(fd.get("energy_today_kwh")),
              grid_status: fd.get("grid_status"),
            }),
          });
          if (!r.ok) return toast("Failed to save reading", "error");
          toast("Manual meter reading logged");
          await tryLiveAPI();
        } else {
          toast("Manual meter logged in demo session");
        }
        closeModal();
        renderAll();
      };
    });
  }

  function updateRoleButton() {
    const btn = document.getElementById("auth-role-btn");
    const scope = state.user.district_scope ? ` (${state.user.district_scope})` : "";
    btn.textContent = `Role: ${state.user.role}${scope}`;
  }

  function openAuthModal() {
    openModal("Sign In / Preview District RBAC", `
      <p class="muted">${state.mode === "live"
        ? "Sign in against FastAPI JWT auth (<code>/api/v1/auth/login</code>) using demo users like <code>admin / Admin@123</code> or <code>dhanbad_coord / District@123</code>."
        : "Offline Demo Mode: switch roles below to preview row-level Jharkhand district isolation."}</p>
      <form id="auth-form">
        ${state.mode === "live" ? `
          <div class="form-grid">
            <div class="form-field"><label>Username</label><input name="username" value="admin" required /></div>
            <div class="form-field"><label>Password</label><input name="password" type="password" value="Admin@123" required /></div>
          </div>` : `
          <div class="form-field"><label>Preview Role / District Scope</label>
            <select name="preset">
              <option value="SUPER_ADMIN|">SUPER_ADMIN (All 12 Districts)</option>
              <option value="DATA_ANALYST|">DATA_ANALYST (All Districts — Read + Import)</option>
              <option value="DISTRICT_COORD|Dhanbad">DISTRICT_COORD (Dhanbad Only)</option>
              <option value="DISTRICT_COORD|Ranchi">DISTRICT_COORD (Ranchi Only)</option>
              <option value="JREDA_VIEWER|">JREDA_VIEWER (Read-Only Auditor)</option>
            </select>
          </div>`}
        <div class="modal-actions">
          <button type="button" class="btn btn-secondary btn-sm" id="cancel-modal">Cancel</button>
          <button type="submit" class="btn btn-primary btn-sm">Apply</button>
        </div>
      </form>`, (body) => {
      body.querySelector("#cancel-modal").onclick = closeModal;
      body.querySelector("#auth-form").onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        if (state.mode === "live") {
          const r = await fetch(`${API_BASE}/auth/login`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ username: fd.get("username"), password: fd.get("password") }),
          });
          const data = await r.json();
          if (!r.ok) return toast(data.detail || "Login failed", "error");
          state.token = data.access_token;
          state.user = data.user;
          toast(`Signed in as ${data.user.username} (${data.user.role})`);
          await tryLiveAPI();
        } else {
          const [role, scope] = String(fd.get("preset")).split("|");
          state.user = { username: role.toLowerCase(), role, district_scope: scope || null };
          toast(`Previewing ${role}${scope ? " — " + scope + " only" : ""}`);
        }
        updateRoleButton();
        closeModal();
        renderAll();
      };
    });
  }

  function renderAll() {
    renderOverview();
    renderFSN();
    renderPOs();
    renderChallans();
    renderRMS();
    renderTicketsAndOoorja();
  }

  function exportJREDA() {
    if (state.mode === "live") {
      window.location.href = `${API_BASE}/reports/jreda/monthly`;
      return;
    }
    const headers = ["Site Code","Site Name","District","Institution Type","Capacity kWp","30d Gen kWh","Specific Yield","CUF %","Uptime %","Ooorja Device ID"];
    const lines = [headers.join(",")];
    state.sites.forEach((s) => {
      lines.push([s.site_code, `"${s.name}"`, s.district, s.institution_type, s.capacity_kwp, s.total_generation_kwh, s.specific_yield_kwh_kwp_day, s.cuf_pct, s.uptime_pct, s.ooorja_device_id || ""].join(","));
    });
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "APS_Power_JREDA_Monthly_Report.csv";
    a.click();
  }

  function bindEvents() {
    const titles = {
      overview: ["Control Tower", "Unified Solar Fleet Monitoring, Inventory Health & Procurement Overview"],
      fsn: ["FSN / ABC & Aging Analytics", "Fast/Slow/Non-moving classification, capital lock-up, and Reorder Point engine"],
      po: ["Purchase Orders", "End-to-end PO quantity tracking: Ordered vs Accepted GRN vs Rejected vs Pending"],
      challans: ["Material in Motion", "Ranchi central store to district hub dispatches, transit aging & discrepancies"],
      rms: ["Solar RMS & Sites", "30 Jharkhand public sites across Schools, Colleges, Police Stations, Courts & Offices"],
      tickets: ["Faults & Ooorja Sync", "CMMS SLA tickets, warranty-eligible RMA swaps, and rush.ooorja.com CSV bridge"],
    };
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".nav-item").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        const v = btn.dataset.view;
        document.querySelectorAll(".view").forEach((sec) => sec.classList.remove("active"));
        document.getElementById(`view-${v}`).classList.add("active");
        document.getElementById("page-title").textContent = titles[v][0];
        document.getElementById("page-subtitle").textContent = titles[v][1];
      });
    });

    document.querySelectorAll("#fsn-filters .pill").forEach((pill) => {
      pill.addEventListener("click", () => {
        document.querySelectorAll("#fsn-filters .pill").forEach((p) => p.classList.remove("active"));
        pill.classList.add("active");
        state.fsnFilter = pill.dataset.fsn;
        renderFSN();
      });
    });

    document.getElementById("inst-filter").addEventListener("change", (e) => {
      state.instFilter = e.target.value;
      renderRMS();
    });

    document.getElementById("global-search").addEventListener("input", (e) => {
      state.search = e.target.value.trim();
      renderAll();
    });

    document.getElementById("export-jreda-btn").addEventListener("click", exportJREDA);
    document.getElementById("modal-close-btn").addEventListener("click", closeModal);
    document.getElementById("modal-backdrop").addEventListener("click", (e) => {
      if (e.target.id === "modal-backdrop") closeModal();
    });
    document.getElementById("open-po-modal-btn").addEventListener("click", openNewPOModal);
    document.getElementById("open-challan-modal-btn").addEventListener("click", openDispatchChallanModal);
    document.getElementById("open-ticket-modal-btn").addEventListener("click", openNewTicketModal);
    document.getElementById("open-meter-modal-btn").addEventListener("click", openManualMeterModal);
    document.getElementById("auth-role-btn").addEventListener("click", openAuthModal);

    document.getElementById("csv-upload-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const out = document.getElementById("csv-upload-result");
      const file = document.getElementById("csv-file-input").files[0];
      const kind = document.getElementById("csv-upload-type").value;
      if (!file) return;
      if (state.mode !== "live") {
        out.innerHTML = `<span style="color:#d97706">Start the FastAPI backend (<code>uvicorn app.main:app</code>) to ingest ${kind} CSV rows into the database.</span>`;
        return;
      }
      const fd = new FormData();
      fd.append("file", file);
      out.textContent = "Uploading, cleaning, and deduplicating...";
      const endpoint = kind === "issues" ? `${API_BASE}/rms/import/ooorja-issues-csv` : `${API_BASE}/rms/import/ooorja-csv`;
      const res = await fetch(endpoint, { method: "POST", body: fd });
      const data = await res.json();
      if (kind === "issues") {
        out.innerHTML = `<span style="color:#059669">Done: Inserted <strong>${data.rows_inserted}</strong>, collapsed bursts <strong>${data.rows_collapsed_burst}</strong>, skipped dups <strong>${data.rows_skipped_duplicate}</strong>, accountability gaps found <strong>${data.qa_summary?.accountability_gaps_closed_without_owner || 0}</strong>.</span>`;
      } else {
        out.innerHTML = `<span style="color:#059669">Done (${data.status}): Inserted <strong>${data.rows_inserted}</strong>, skipped duplicates <strong>${data.rows_skipped_duplicate}</strong>, rejected <strong>${data.rows_rejected}</strong>.</span>`;
      }
      toast("Ooorja Rush CSV processed");
      await tryLiveAPI();
      renderAll();
    });
  }

  async function init() {
    bindEvents();
    const ok = await tryLiveAPI();
    if (!ok) loadSnapshot();
    setModeBadge();
    updateRoleButton();
    renderAll();
  }

  init();
})();
