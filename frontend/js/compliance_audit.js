/**
 * AgriGrid — Platform Admin Audit Controller (Increment 5 — Phase 2, Part A)
 * Read-only audit ledger across three views: Orders, Holdings, Decisions.
 * Consumes GET /api/admin/audit/orders, /audit/holdings, /audit/decisions.
 * Zero mutation actions or action buttons on this page.
 */

const BASE_ORIGIN = 'http://127.0.0.1:5000';
const API_BASE_URL = `${BASE_ORIGIN}/api`;

// =========================================================================
// 1. AUTH GUARD & SESSION VALIDATION
// =========================================================================
const token = sessionStorage.getItem('agrigrid_token');
const userJson = sessionStorage.getItem('agrigrid_user');

if (!token || !userJson) {
  window.location.replace('index.html');
}

let currentUser = null;
try {
  currentUser = JSON.parse(userJson);
} catch (e) {
  sessionStorage.removeItem('agrigrid_token');
  sessionStorage.removeItem('agrigrid_user');
  window.location.replace('index.html');
}

if (currentUser && currentUser.role === 'farmer') {
  window.location.replace('dashboard.html');
} else if (currentUser && currentUser.role === 'buyer') {
  window.location.replace('buyer_dashboard.html');
} else if (currentUser && currentUser.role === 'transporter') {
  window.location.replace('transporter_dashboard.html');
} else if (currentUser && currentUser.role !== 'compliance_officer') {
  window.location.replace('index.html');
}

function getAuthHeaders() {
  return {
    'Content-Type': 'application/json',
    'Authorization': `Bearer ${sessionStorage.getItem('agrigrid_token')}`
  };
}

// =========================================================================
// 2. DOM ELEMENTS & VIEW CONFIGURATION
// =========================================================================
const headerOfficerName = document.getElementById('headerOfficerName');
const headerRoleBadge = document.getElementById('headerRoleBadge');
const headerUsername = document.getElementById('headerUsername');
const userAvatar = document.getElementById('userAvatar');
const logoutBtn = document.getElementById('logoutBtn');
const toastContainer = document.getElementById('toastContainer');
const auditAlertBox = document.getElementById('auditAlertBox');

const tabLinks = Array.from(document.querySelectorAll('.order-chips-bar [data-view]'));
const auditFilterLabel = document.getElementById('auditFilterLabel');
const auditFilterSelect = document.getElementById('auditFilterSelect');
const auditSectionNo = document.getElementById('auditSectionNo');
const auditHeading = document.getElementById('auditHeading');
const auditCountBadge = document.getElementById('auditCountBadge');

const auditTable = document.getElementById('auditTable');
const auditTableHead = document.getElementById('auditTableHead');
const auditTableBody = document.getElementById('auditTableBody');
const auditEmpty = document.getElementById('auditEmpty');
const auditEmptyTitle = document.getElementById('auditEmptyTitle');
const auditEmptyDesc = document.getElementById('auditEmptyDesc');
const auditLoading = document.getElementById('auditLoading');

const VIEW_CONFIG = {
  orders: {
    no: '01',
    heading: 'Orders Ledger',
    endpoint: '/admin/audit/orders',
    filterParam: 'status',
    filterLabel: 'Order Status',
    emptyTitle: 'No orders in ledger',
    emptyDesc: 'No marketplace orders matched the selected filter.',
    options: [
      { value: '', label: 'All Order Statuses' },
      { value: 'Escrow_Funded', label: 'Awaiting Transporter' },
      { value: 'In_Transit', label: 'In Transit' },
      { value: 'Delivered', label: 'Delivered' },
      { value: 'Completed', label: 'Completed' },
      { value: 'Cancelled', label: 'Cancelled' },
      { value: 'Disputed', label: 'Disputed' }
    ],
    columns: ['Order #', 'Parties', 'Crop & Quantities', 'Amount & Fee', 'Statuses', 'Timestamps']
  },
  holdings: {
    no: '02',
    heading: 'Escrow & Fee Holdings',
    endpoint: '/admin/audit/holdings',
    filterParam: 'status',
    filterLabel: 'Holding Status',
    emptyTitle: 'No holdings in ledger',
    emptyDesc: 'No escrow or delivery-fee holdings matched the selected filter.',
    options: [
      { value: '', label: 'All Holding Statuses' },
      { value: 'HELD', label: 'Held in Escrow' },
      { value: 'RELEASED', label: 'Released' },
      { value: 'REFUNDED', label: 'Refunded to Buyer' },
      { value: 'DISPUTED', label: 'Frozen (In Dispute)' },
      { value: 'SETTLED', label: 'Partially Settled' }
    ],
    columns: ['Order #', 'Crop Escrow', 'Escrow Release Ref & Date', 'Delivery Fee Holding', 'Fee Release Ref & Date']
  },
  decisions: {
    no: '03',
    heading: 'Officer Decisions Log',
    endpoint: '/admin/audit/decisions',
    filterParam: 'decision_type',
    filterLabel: 'Decision Type',
    emptyTitle: 'No officer decisions recorded',
    emptyDesc: 'No platform admin decisions matched the selected type filter.',
    options: [
      { value: '', label: 'All Decision Types' },
      { value: 'adjudication', label: 'Dispute Adjudication' },
      { value: 'suspension', label: 'Account Suspension' },
      { value: 'reinstatement', label: 'Account Reinstatement' },
      { value: 'provisioning', label: 'Admin Provisioning' }
    ],
    columns: ['Officer', 'Type', 'Subject', 'Outcome', 'Reason', 'Date']
  }
};

let activeView = 'orders';
let activeFilter = '';
let fetchSequence = 0;

// =========================================================================
// 3. HELPERS (Humanised Labels, Formatting, Safe DOM Construction)
// =========================================================================
function createTextElement(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined && text !== null) el.textContent = String(text);
  return el;
}

function formatRs(val, fallback = '—') {
  if (val === null || val === undefined || val === '') return fallback;
  const num = Number(val);
  if (!Number.isFinite(num)) return fallback;
  const hasFraction = Math.abs(num - Math.round(num)) >= 0.005;
  return `Rs ${num.toLocaleString('en-US', {
    minimumFractionDigits: hasFraction ? 2 : 0,
    maximumFractionDigits: hasFraction ? 2 : 0
  })}`;
}

function formatQtyKg(val) {
  if (val === null || val === undefined || val === '') return null;
  const num = Number(val);
  if (!Number.isFinite(num)) return null;
  const hasFraction = Math.abs(num - Math.round(num)) >= 0.005;
  return `${num.toLocaleString('en-US', {
    minimumFractionDigits: hasFraction ? 2 : 0,
    maximumFractionDigits: hasFraction ? 2 : 0
  })} kg`;
}

function formatTimestamp(isoStr, fallback = '—') {
  if (!isoStr) return fallback;
  const raw = String(isoStr);
  if (raw.length >= 16) {
    return `${raw.replace('T', ' ').substring(0, 16)} UTC`;
  }
  return raw;
}

function formatOrderStatusLabel(rawStatus) {
  const map = {
    Escrow_Funded: 'Awaiting Transporter',
    In_Transit: 'In Transit',
    Delivered: 'Delivered',
    Completed: 'Completed',
    Cancelled: 'Cancelled',
    Disputed: 'Disputed'
  };
  return map[rawStatus] || 'Unknown Status';
}

function getOrderBadgeClass(rawStatus) {
  const map = {
    Escrow_Funded: 'escrow-funded',
    In_Transit: 'in-transit',
    Delivered: 'delivered',
    Completed: 'completed',
    Cancelled: 'cancelled',
    Disputed: 'disputed'
  };
  return map[rawStatus] || 'cancelled';
}

function formatHoldingStatusLabel(rawStatus) {
  const map = {
    HELD: 'Held in Escrow',
    RELEASED: 'Released to Farmer',
    REFUNDED: 'Refunded to Buyer',
    DISPUTED: 'Frozen (In Dispute)',
    SETTLED: 'Partially Settled'
  };
  const key = String(rawStatus || '').toUpperCase();
  return map[key] || 'Not Posted';
}

function formatFeeStatusLabel(rawStatus) {
  const map = {
    HELD: 'Held in Escrow',
    RELEASED: 'Paid to Transporter',
    REFUNDED: 'Refunded to Buyer',
    DISPUTED: 'Frozen (In Dispute)'
  };
  if (!rawStatus) return 'No Fee Holding';
  const key = String(rawStatus || '').toUpperCase();
  return map[key] || 'Unknown Holding';
}

function getHoldingBadgeClass(rawStatus) {
  const key = String(rawStatus || '').toUpperCase();
  if (key === 'DISPUTED') return 'disputed';
  if (key === 'RELEASED' || key === 'SETTLED') return 'completed';
  if (key === 'REFUNDED') return 'cancelled';
  if (key === 'HELD') return 'escrow-funded';
  return 'cancelled';
}

function formatDecisionTypeLabel(rawType) {
  const map = {
    adjudication: 'Dispute Adjudication',
    suspension: 'Account Suspension',
    reinstatement: 'Account Reinstatement',
    provisioning: 'Admin Provisioning'
  };
  const key = String(rawType || '').toLowerCase();
  return map[key] || 'Platform Action';
}

function formatDecisionOutcomeLabel(rawOutcome) {
  const map = {
    release: 'Released to Farmer',
    refund: 'Refunded to Buyer',
    settle_at_quantity: 'Settled at Quantity',
    suspended: 'Suspended',
    reinstated: 'Reinstated',
    created: 'Created'
  };
  const key = String(rawOutcome || '').toLowerCase();
  return map[key] || 'Recorded';
}

function getDecisionOutcomeBadgeClass(rawOutcome) {
  const key = String(rawOutcome || '').toLowerCase();
  if (key === 'release' || key === 'created') return 'completed';
  if (key === 'reinstated') return 'active';
  if (key === 'settle_at_quantity') return 'delivered';
  if (key === 'suspended') return 'disputed';
  if (key === 'refund') return 'cancelled';
  return 'escrow-funded';
}

function formatSubjectText(item) {
  const sType = String(item.subject_type || '').toLowerCase();
  if (sType === 'order') return `Order #${item.subject_id}`;
  if (sType === 'user') return `User #${item.subject_id}`;
  return `#${item.subject_id}`;
}

function showPageAlert(message) {
  if (!auditAlertBox) return;
  auditAlertBox.textContent = message;
  auditAlertBox.classList.remove('hidden');
}

function clearPageAlert() {
  if (!auditAlertBox) return;
  auditAlertBox.textContent = '';
  auditAlertBox.classList.add('hidden');
}

function showToast(message, type = 'info') {
  if (!toastContainer) return;

  const isSuccess = type === 'success';
  const isError = type === 'error';
  const toastTypeClass = isSuccess ? 'toast-success' : (isError ? 'toast-error' : '');

  const iconSvg = isSuccess
    ? `<svg width="20" height="20" fill="none" stroke="currentColor" viewBox="0 0 24 24">
         <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"></path>
       </svg>`
    : (isError
      ? `<svg width="20" height="20" fill="none" stroke="currentColor" viewBox="0 0 24 24">
           <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path>
         </svg>`
      : `<svg width="20" height="20" fill="none" stroke="currentColor" viewBox="0 0 24 24">
           <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path>
         </svg>`);

  const toast = document.createElement('div');
  toast.className = `toast-banner ${toastTypeClass}`;

  const content = document.createElement('div');
  content.className = 'toast-content';
  content.innerHTML = iconSvg;
  content.appendChild(createTextElement('div', 'toast-text', message));

  const dismiss = document.createElement('button');
  dismiss.type = 'button';
  dismiss.className = 'toast-dismiss';
  dismiss.setAttribute('aria-label', 'Dismiss notification');
  dismiss.innerHTML = `<svg width="16" height="16" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/>
  </svg>`;
  dismiss.addEventListener('click', () => toast.remove());

  toast.appendChild(content);
  toast.appendChild(dismiss);
  toastContainer.appendChild(toast);

  setTimeout(() => {
    if (toast.parentElement) toast.remove();
  }, 5000);
}

function setLoading(isLoading) {
  if (auditLoading) auditLoading.classList.toggle('hidden', !isLoading);
  if (isLoading) {
    if (auditTable) auditTable.classList.add('hidden');
    if (auditEmpty) auditEmpty.classList.add('hidden');
  }
}

function handleAuthOrRoleError(status, resData) {
  if (status === 401) {
    showToast('Session expired. Please log in again.', 'error');
    sessionStorage.removeItem('agrigrid_token');
    sessionStorage.removeItem('agrigrid_user');
    setTimeout(() => window.location.replace('index.html'), 900);
    return true;
  }
  if (status === 403) {
    const msg = (resData && resData.error) ? resData.error : 'Access denied.';
    showPageAlert(msg);
    showToast(msg, 'error');
    if (auditTable) auditTable.classList.add('hidden');
    if (auditEmpty) auditEmpty.classList.add('hidden');
    return true;
  }
  return false;
}

// =========================================================================
// 4. PROFILE INITIALIZATION
// =========================================================================
function initProfileHeader() {
  if (!currentUser) return;
  const displayName = currentUser.full_name || currentUser.username || 'Platform Admin';
  if (headerOfficerName) headerOfficerName.textContent = displayName;
  if (headerRoleBadge) headerRoleBadge.textContent = 'Platform Admin';
  if (headerUsername) {
    headerUsername.textContent = currentUser.username ? `@${currentUser.username}` : 'Read-Only Audit';
  }
  if (userAvatar) {
    userAvatar.textContent = displayName.charAt(0).toUpperCase();
  }
}

// =========================================================================
// 5. VIEW SWITCHING & FILTER CONTROLS
// =========================================================================
function syncViewControls() {
  const cfg = VIEW_CONFIG[activeView];

  tabLinks.forEach((tab) => {
    const isCurrent = tab.dataset.view === activeView;
    tab.classList.toggle('active', isCurrent);
    tab.setAttribute('aria-selected', isCurrent ? 'true' : 'false');
  });

  if (auditSectionNo) auditSectionNo.textContent = cfg.no;
  if (auditHeading) auditHeading.textContent = cfg.heading;
  if (auditFilterLabel) auditFilterLabel.textContent = cfg.filterLabel;

  if (auditFilterSelect) {
    auditFilterSelect.innerHTML = '';
    cfg.options.forEach((opt) => {
      const optionEl = document.createElement('option');
      optionEl.value = opt.value;
      optionEl.textContent = opt.label;
      if (opt.value === activeFilter) optionEl.selected = true;
      auditFilterSelect.appendChild(optionEl);
    });
  }

  if (auditTable) {
    auditTable.classList.toggle('audit-holdings-table', activeView === 'holdings');
  }

  if (auditTableHead) {
    auditTableHead.innerHTML = '';
    const tr = document.createElement('tr');
    cfg.columns.forEach((colName) => {
      const th = createTextElement('th', '', colName);
      th.setAttribute('scope', 'col');
      th.style.textAlign = 'left';
      tr.appendChild(th);
    });
    auditTableHead.appendChild(tr);
  }
}

// =========================================================================
// 6. DATA FETCHING & TABLE RENDERING
// =========================================================================
async function fetchAuditView() {
  const seq = ++fetchSequence;
  const cfg = VIEW_CONFIG[activeView];
  clearPageAlert();
  setLoading(true);

  let url = `${API_BASE_URL}${cfg.endpoint}`;
  if (activeFilter) {
    const params = new URLSearchParams();
    params.set(cfg.filterParam, activeFilter);
    url += `?${params.toString()}`;
  }

  try {
    const resp = await fetch(url, {
      method: 'GET',
      headers: getAuthHeaders()
    });
    const resData = await resp.json().catch(() => ({}));

    if (seq !== fetchSequence) return;
    setLoading(false);

    if (handleAuthOrRoleError(resp.status, resData)) return;

    if (resp.ok && resData && resData.success) {
      const rows = Array.isArray(resData.data) ? resData.data : [];
      renderAuditRows(rows);
    } else {
      const errMsg = (resData && resData.error) ? resData.error : 'Unable to load audit ledger.';
      showPageAlert(errMsg);
      showToast(errMsg, 'error');
      renderAuditRows([]);
    }
  } catch (err) {
    if (seq !== fetchSequence) return;
    console.error('Error fetching audit view:', err);
    setLoading(false);
    const netMsg = 'Network error while connecting to the audit ledger.';
    showPageAlert(netMsg);
    showToast(netMsg, 'error');
    renderAuditRows([]);
  }
}

function renderAuditRows(rows) {
  if (!auditTableBody || !auditTable || !auditEmpty) return;

  const cfg = VIEW_CONFIG[activeView];
  if (auditCountBadge) {
    auditCountBadge.textContent = `${rows.length} ${rows.length === 1 ? 'Record' : 'Records'}`;
  }

  auditTableBody.innerHTML = '';

  if (rows.length === 0) {
    auditTable.classList.add('hidden');
    auditEmpty.classList.remove('hidden');
    if (auditEmptyTitle) auditEmptyTitle.textContent = cfg.emptyTitle;
    if (auditEmptyDesc) auditEmptyDesc.textContent = cfg.emptyDesc;
    return;
  }

  auditEmpty.classList.add('hidden');
  auditTable.classList.remove('hidden');

  if (activeView === 'orders') {
    renderOrdersRows(rows);
  } else if (activeView === 'holdings') {
    renderHoldingsRows(rows);
  } else {
    renderDecisionsRows(rows);
  }
}

function renderOrdersRows(rows) {
  rows.forEach((item) => {
    const tr = document.createElement('tr');

    // 1. Order #
    const orderTd = document.createElement('td');
    orderTd.appendChild(createTextElement('div', 'cell-id', item.order_number || `ORD-${item.order_id}`));
    orderTd.appendChild(createTextElement('div', 'cell-date', `Order #${item.order_id}`));
    tr.appendChild(orderTd);

    // 2. Parties
    const partiesTd = document.createElement('td');
    partiesTd.appendChild(createTextElement('div', '', `Buyer: ${item.buyer_username || '—'}`));
    partiesTd.appendChild(createTextElement('div', 'cell-date', `Farmer: ${item.farmer_username || '—'}`));
    tr.appendChild(partiesTd);

    // 3. Crop & Quantities
    const qtyTd = document.createElement('td');
    const orderedText = formatQtyKg(item.ordered_quantity_kg) || '—';
    qtyTd.appendChild(createTextElement('div', '', `${item.crop_name || 'Crop'} · ${orderedText}`));

    const qtyParts = [];
    const loadedText = formatQtyKg(item.loaded_quantity_kg);
    const receivedText = formatQtyKg(item.received_quantity_kg);
    const settledText = formatQtyKg(item.settled_quantity_kg);
    if (loadedText) qtyParts.push(`Loaded ${loadedText}`);
    if (receivedText) qtyParts.push(`Received ${receivedText}`);
    if (settledText) qtyParts.push(`Settled ${settledText}`);
    if (qtyParts.length > 0) {
      qtyTd.appendChild(createTextElement('div', 'cell-date', qtyParts.join(' · ')));
    }
    tr.appendChild(qtyTd);

    // 4. Amount & Fee
    const moneyTd = document.createElement('td');
    moneyTd.appendChild(createTextElement('div', 'cell-price', formatRs(item.total_amount_pkr)));
    const feeStr = formatRs(item.delivery_fee_pkr, 'No fee');
    moneyTd.appendChild(createTextElement('div', 'cell-date', `Fee: ${feeStr}`));
    tr.appendChild(moneyTd);

    // 5. Statuses
    const statusTd = document.createElement('td');
    const orderPill = createTextElement(
      'span',
      `status ${getOrderBadgeClass(item.order_status)}`,
      formatOrderStatusLabel(item.order_status)
    );
    statusTd.appendChild(orderPill);
    statusTd.appendChild(
      createTextElement('div', 'cell-date', `Escrow: ${formatHoldingStatusLabel(item.escrow_status)}`)
    );
    if (item.fee_status) {
      statusTd.appendChild(
        createTextElement('div', 'cell-date', `Fee: ${formatFeeStatusLabel(item.fee_status)}`)
      );
    }
    tr.appendChild(statusTd);

    // 6. Timestamps
    const datesTd = document.createElement('td');
    datesTd.appendChild(createTextElement('div', 'cell-date', `Created: ${formatTimestamp(item.created_at)}`));
    datesTd.appendChild(createTextElement('div', 'cell-date', `Updated: ${formatTimestamp(item.updated_at)}`));
    tr.appendChild(datesTd);

    auditTableBody.appendChild(tr);
  });
}

function renderHoldingsRows(rows) {
  rows.forEach((item) => {
    const tr = document.createElement('tr');

    // 1. Order #
    const orderTd = document.createElement('td');
    orderTd.appendChild(createTextElement('div', 'cell-id', item.order_number || `ORD-${item.order_id}`));
    orderTd.appendChild(createTextElement('div', 'cell-date', `Order #${item.order_id}`));
    tr.appendChild(orderTd);

    // 2. Crop Escrow
    const escrowTd = document.createElement('td');
    escrowTd.appendChild(createTextElement('div', 'cell-price', formatRs(item.held_amount_pkr)));
    escrowTd.appendChild(
      createTextElement(
        'span',
        `status ${getHoldingBadgeClass(item.escrow_status)}`,
        formatHoldingStatusLabel(item.escrow_status)
      )
    );
    tr.appendChild(escrowTd);

    // 3. Escrow Release Ref & Date
    const escrowRefTd = document.createElement('td');
    escrowRefTd.appendChild(
      createTextElement('div', 'cell-id cell-holding-ref', item.escrow_release_tx_ref || 'Pending release')
    );
    escrowRefTd.appendChild(
      createTextElement(
        'div',
        'cell-date',
        item.escrow_released_at ? formatTimestamp(item.escrow_released_at) : 'Not released yet'
      )
    );
    tr.appendChild(escrowRefTd);

    // 4. Delivery Fee Holding
    const feeTd = document.createElement('td');
    const hasFee = item.fee_held_amount_pkr !== null && item.fee_held_amount_pkr !== undefined;
    feeTd.appendChild(
      createTextElement(
        'div',
        hasFee ? 'cell-price' : 'cell-price-na',
        hasFee ? formatRs(item.fee_held_amount_pkr) : 'No fee posted'
      )
    );
    feeTd.appendChild(
      createTextElement(
        'span',
        `status ${getHoldingBadgeClass(item.fee_status)}`,
        formatFeeStatusLabel(item.fee_status)
      )
    );
    tr.appendChild(feeTd);

    // 5. Fee Release Ref & Date
    const feeRefTd = document.createElement('td');
    const feeRefText = item.fee_release_tx_ref || (item.fee_status ? 'Pending release' : '—');
    const feeDateText = item.fee_released_at
      ? formatTimestamp(item.fee_released_at)
      : (item.fee_status ? 'Not released yet' : '—');
    feeRefTd.appendChild(createTextElement('div', 'cell-id cell-holding-ref', feeRefText));
    feeRefTd.appendChild(createTextElement('div', 'cell-date', feeDateText));
    tr.appendChild(feeRefTd);

    auditTableBody.appendChild(tr);
  });
}

function renderDecisionsRows(rows) {
  rows.forEach((item) => {
    const tr = document.createElement('tr');

    // 1. Officer
    const officerTd = document.createElement('td');
    const officerLabel = item.officer_username || `Officer #${item.officer_user_id}`;
    officerTd.appendChild(createTextElement('div', 'cell-id', officerLabel));
    tr.appendChild(officerTd);

    // 2. Type
    const typeTd = document.createElement('td');
    typeTd.appendChild(createTextElement('span', '', formatDecisionTypeLabel(item.decision_type)));
    tr.appendChild(typeTd);

    // 3. Subject
    const subjectTd = document.createElement('td');
    subjectTd.appendChild(createTextElement('div', '', formatSubjectText(item)));
    const settledQty = formatQtyKg(item.settled_quantity_kg);
    if (settledQty) {
      subjectTd.appendChild(createTextElement('div', 'cell-date', `Settled qty: ${settledQty}`));
    }
    tr.appendChild(subjectTd);

    // 4. Outcome
    const outcomeTd = document.createElement('td');
    outcomeTd.appendChild(
      createTextElement(
        'span',
        `status ${getDecisionOutcomeBadgeClass(item.outcome)}`,
        formatDecisionOutcomeLabel(item.outcome)
      )
    );
    tr.appendChild(outcomeTd);

    // 5. Reason
    const reasonTd = document.createElement('td');
    reasonTd.appendChild(createTextElement('span', '', item.reason || '—'));
    tr.appendChild(reasonTd);

    // 6. Date
    const dateTd = document.createElement('td');
    dateTd.appendChild(createTextElement('span', 'cell-date', formatTimestamp(item.created_at)));
    tr.appendChild(dateTd);

    auditTableBody.appendChild(tr);
  });
}

// =========================================================================
// 7. ORCHESTRATION & EVENTS
// =========================================================================
document.addEventListener('DOMContentLoaded', () => {
  initProfileHeader();

  // Honour URL hash (#orders, #holdings, #decisions) if navigated directly
  const initialHash = (window.location.hash || '').replace('#', '').toLowerCase();
  if (VIEW_CONFIG[initialHash]) {
    activeView = initialHash;
  }

  syncViewControls();
  fetchAuditView();

  tabLinks.forEach((tab) => {
    tab.addEventListener('click', (e) => {
      e.preventDefault();
      const targetView = tab.dataset.view;
      if (!targetView || !VIEW_CONFIG[targetView] || targetView === activeView) return;
      activeView = targetView;
      activeFilter = '';
      if (window.history && window.history.replaceState) {
        window.history.replaceState(null, '', `#${activeView}`);
      }
      syncViewControls();
      fetchAuditView();
    });
  });

  if (auditFilterSelect) {
    auditFilterSelect.addEventListener('change', () => {
      activeFilter = auditFilterSelect.value || '';
      fetchAuditView();
    });
  }

  if (logoutBtn) {
    logoutBtn.addEventListener('click', async () => {
      try {
        await fetch(`${API_BASE_URL}/auth/logout`, {
          method: 'POST',
          headers: getAuthHeaders()
        }).catch(() => {});
      } finally {
        sessionStorage.removeItem('agrigrid_token');
        sessionStorage.removeItem('agrigrid_user');
        window.location.replace('index.html');
      }
    });
  }
});
