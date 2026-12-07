/**
 * AgriGrid — Platform Admin Disputes Controller (Increment 5 — Phase 2, Part A)
 * Manages GET /api/admin/disputes listing and POST /api/admin/disputes/<id>/adjudicate
 * for Platform Admin (compliance_officer) adjudication of disputed orders.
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
// 2. DOM ELEMENTS
// =========================================================================
const headerOfficerName = document.getElementById('headerOfficerName');
const headerRoleBadge = document.getElementById('headerRoleBadge');
const headerUsername = document.getElementById('headerUsername');
const userAvatar = document.getElementById('userAvatar');
const logoutBtn = document.getElementById('logoutBtn');
const refreshDisputesBtn = document.getElementById('refreshDisputesBtn');
const toastContainer = document.getElementById('toastContainer');
const disputesAlertBox = document.getElementById('disputesAlertBox');

const disputesTable = document.getElementById('disputesTable');
const disputesTableBody = document.getElementById('disputesTableBody');
const disputesEmpty = document.getElementById('disputesEmpty');
const disputesLoading = document.getElementById('disputesLoading');
const disputesCountBadge = document.getElementById('disputesCountBadge');

// =========================================================================
// 3. HELPERS (Humanised Labels, Formatting, Safe DOM Construction)
// =========================================================================
function createTextElement(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined && text !== null) el.textContent = String(text);
  return el;
}

function formatTotalRs(val) {
  const num = Number(val);
  if (!Number.isFinite(num)) return '—';
  const hasFraction = Math.abs(num - Math.round(num)) >= 0.005;
  return `Rs ${num.toLocaleString('en-US', {
    minimumFractionDigits: hasFraction ? 2 : 0,
    maximumFractionDigits: hasFraction ? 2 : 0
  })}`;
}

function formatFeeRs(val) {
  if (val === null || val === undefined || val === '') return 'No fee posted';
  const num = Number(val);
  if (!Number.isFinite(num)) return 'No fee posted';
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

function formatTimestamp(isoStr) {
  if (!isoStr) return '—';
  const raw = String(isoStr);
  if (raw.length >= 16) {
    return `${raw.replace('T', ' ').substring(0, 16)} UTC`;
  }
  return raw;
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
  return map[key] || String(rawStatus);
}

function getHoldingBadgeClass(rawStatus) {
  const key = String(rawStatus || '').toUpperCase();
  if (key === 'DISPUTED') return 'disputed';
  if (key === 'RELEASED' || key === 'SETTLED') return 'completed';
  if (key === 'REFUNDED') return 'cancelled';
  if (key === 'HELD') return 'escrow-funded';
  return 'cancelled';
}

function showPageAlert(message) {
  if (!disputesAlertBox) return;
  disputesAlertBox.textContent = message;
  disputesAlertBox.classList.remove('hidden');
}

function clearPageAlert() {
  if (!disputesAlertBox) return;
  disputesAlertBox.textContent = '';
  disputesAlertBox.classList.add('hidden');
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
  if (disputesLoading) disputesLoading.classList.toggle('hidden', !isLoading);
  if (isLoading) {
    if (disputesTable) disputesTable.classList.add('hidden');
    if (disputesEmpty) disputesEmpty.classList.add('hidden');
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
    if (disputesTable) disputesTable.classList.add('hidden');
    if (disputesEmpty) disputesEmpty.classList.add('hidden');
    return true;
  }
  return false;
}

// =========================================================================
// 4. PROFILE INITIALIZATION
// =========================================================================
function initProfileHeader() {
  if (!currentUser) return;
  const uname = currentUser.username || 'compliance_officer';
  if (headerOfficerName) headerOfficerName.textContent = uname;
  if (headerRoleBadge) headerRoleBadge.textContent = 'Platform Admin';
  if (headerUsername) headerUsername.textContent = 'Dispute Resolution';
  if (userAvatar) userAvatar.textContent = uname.charAt(0).toUpperCase();
}

// =========================================================================
// 5. DISPUTES LISTING & ADJUDICATION
// =========================================================================
async function fetchDisputes() {
  clearPageAlert();
  setLoading(true);

  try {
    const resp = await fetch(`${API_BASE_URL}/admin/disputes`, {
      method: 'GET',
      headers: getAuthHeaders()
    });
    const resData = await resp.json().catch(() => null);
    setLoading(false);

    if (handleAuthOrRoleError(resp.status, resData)) return;

    if (!resp.ok || !resData || !resData.success) {
      const errMsg = (resData && resData.error) ? resData.error : 'Unable to load disputed orders.';
      showPageAlert(errMsg);
      showToast(errMsg, 'error');
      renderDisputes([]);
      return;
    }

    const items = Array.isArray(resData.data) ? resData.data : [];
    renderDisputes(items);
  } catch (err) {
    console.error('Failed to fetch disputes:', err);
    setLoading(false);
    const netMsg = `Network error reaching AgriGrid Gateway at ${API_BASE_URL}.`;
    showPageAlert(netMsg);
    showToast(netMsg, 'error');
    renderDisputes([]);
  }
}

function renderDisputes(items) {
  if (!disputesTableBody) return;
  disputesTableBody.innerHTML = '';

  const count = items.length;
  if (disputesCountBadge) {
    disputesCountBadge.textContent = `${count} ${count === 1 ? 'Disputed Order' : 'Disputed Orders'}`;
  }

  if (count === 0) {
    if (disputesTable) disputesTable.classList.add('hidden');
    if (disputesEmpty) disputesEmpty.classList.remove('hidden');
    return;
  }

  if (disputesEmpty) disputesEmpty.classList.add('hidden');
  if (disputesTable) disputesTable.classList.remove('hidden');

  items.forEach((item) => {
    const tr = document.createElement('tr');
    const orderId = item.order_id;

    // 1. Order # + Crop & Qty details (including received quantity when recorded)
    const orderTd = document.createElement('td');
    orderTd.className = 'cell-id';
    const ordNum = createTextElement('div', 'mono', item.order_number || `#${orderId}`);
    ordNum.style.fontWeight = '600';
    ordNum.style.color = 'var(--ink)';
    orderTd.appendChild(ordNum);

    const orderedQty = formatQtyKg(item.ordered_quantity_kg);
    const cropLine = item.crop_name ? `${item.crop_name}${orderedQty ? ` · ${orderedQty}` : ''}` : (orderedQty || '');
    if (cropLine) {
      const sub = createTextElement('div', 'cell-date', cropLine);
      sub.style.marginTop = '2px';
      orderTd.appendChild(sub);
    }

    const receivedQty = formatQtyKg(item.received_quantity_kg);
    if (receivedQty) {
      const recv = createTextElement('div', 'cell-date', `Received: ${receivedQty}`);
      recv.style.color = 'var(--clay)';
      recv.style.fontWeight = '600';
      recv.style.marginTop = '2px';
      orderTd.appendChild(recv);
    }

    if (item.updated_at) {
      const upd = createTextElement('div', 'cell-date', `Updated ${formatTimestamp(item.updated_at)}`);
      upd.style.fontSize = '11px';
      upd.style.marginTop = '2px';
      orderTd.appendChild(upd);
    }
    tr.appendChild(orderTd);

    // 2. Buyer
    const buyerTd = document.createElement('td');
    buyerTd.appendChild(createTextElement('div', 'crop-name', item.buyer_company_name || item.buyer_username || '—'));
    if (item.buyer_company_name && item.buyer_username) {
      buyerTd.appendChild(createTextElement('div', 'cell-date', item.buyer_username));
    }
    tr.appendChild(buyerTd);

    // 3. Farmer
    const farmerTd = document.createElement('td');
    farmerTd.appendChild(createTextElement('div', 'crop-name', item.farm_name || item.farmer_username || '—'));
    if (item.farm_name && item.farmer_username) {
      farmerTd.appendChild(createTextElement('div', 'cell-date', item.farmer_username));
    }
    tr.appendChild(farmerTd);

    // 4. Crop Amount
    const cropAmtTd = document.createElement('td');
    cropAmtTd.className = 'cell-price';
    cropAmtTd.textContent = formatTotalRs(item.total_amount_pkr);
    tr.appendChild(cropAmtTd);

    // 5. Delivery Fee
    const feeTd = document.createElement('td');
    if (item.delivery_fee_pkr !== null && item.delivery_fee_pkr !== undefined) {
      feeTd.className = 'cell-price';
      feeTd.textContent = formatFeeRs(item.delivery_fee_pkr);
    } else {
      feeTd.className = 'cell-price-na';
      feeTd.textContent = 'No fee posted';
    }
    tr.appendChild(feeTd);

    // 6. Escrow & Fee Status (Humanised)
    const statusTd = document.createElement('td');
    const escrowWrap = document.createElement('div');
    const escrowBadge = createTextElement(
      'span',
      `status ${getHoldingBadgeClass(item.escrow_status)}`,
      `Escrow: ${formatHoldingStatusLabel(item.escrow_status)}`
    );
    escrowWrap.appendChild(escrowBadge);
    statusTd.appendChild(escrowWrap);

    if (item.fee_status) {
      const feeWrap = document.createElement('div');
      feeWrap.style.marginTop = '5px';
      const feeBadge = createTextElement(
        'span',
        `status ${getHoldingBadgeClass(item.fee_status)}`,
        `Fee: ${formatFeeStatusLabel(item.fee_status)}`
      );
      feeWrap.appendChild(feeBadge);
      statusTd.appendChild(feeWrap);
    } else {
      const noFeeLine = createTextElement('div', 'cell-date', 'Fee: No fee holding');
      noFeeLine.style.marginTop = '4px';
      statusTd.appendChild(noFeeLine);
    }
    tr.appendChild(statusTd);

    // 7. Adjudication Form (Release to farmer / Refund to buyer only + required reason)
    const actionTd = document.createElement('td');
    actionTd.className = 'cell-actions';
    actionTd.style.textAlign = 'left';

    const form = document.createElement('form');
    form.setAttribute('novalidate', 'novalidate');
    form.style.display = 'flex';
    form.style.flexDirection = 'column';
    form.style.gap = '6px';
    form.style.minWidth = '210px';

    const selectEl = document.createElement('select');
    selectEl.className = 'status-select';
    selectEl.style.width = '100%';
    selectEl.style.minHeight = '34px';
    selectEl.style.padding = '5px 30px 5px 10px';
    selectEl.style.fontSize = '12.5px';
    selectEl.setAttribute('aria-label', `Adjudication outcome for ${item.order_number || `#${orderId}`}`);

    const optRelease = document.createElement('option');
    optRelease.value = 'release';
    optRelease.textContent = 'Release to farmer';
    const optRefund = document.createElement('option');
    optRefund.value = 'refund';
    optRefund.textContent = 'Refund to buyer';
    selectEl.appendChild(optRelease);
    selectEl.appendChild(optRefund);

    const reasonInput = document.createElement('input');
    reasonInput.type = 'text';
    reasonInput.required = true;
    reasonInput.maxLength = 500;
    reasonInput.placeholder = 'Reason for ruling (required)';
    reasonInput.setAttribute('aria-label', `Ruling reason for ${item.order_number || `#${orderId}`}`);
    reasonInput.style.width = '100%';
    reasonInput.style.minHeight = '34px';
    reasonInput.style.padding = '6px 10px';
    reasonInput.style.borderRadius = '10px';
    reasonInput.style.border = '1.5px solid var(--line)';
    reasonInput.style.background = 'var(--paper)';
    reasonInput.style.color = 'var(--ink)';
    reasonInput.style.fontSize = '12.5px';

    const errMsgEl = createTextElement('div', 'cell-date hidden', '');
    errMsgEl.style.color = 'var(--danger)';
    errMsgEl.style.fontWeight = '600';
    errMsgEl.style.fontSize = '11.5px';

    const submitBtn = createTextElement('button', 'btn small', 'Submit Ruling');
    submitBtn.type = 'submit';
    submitBtn.style.minHeight = '34px';
    submitBtn.style.padding = '6px 14px';
    submitBtn.style.fontSize = '12.5px';

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      clearPageAlert();
      errMsgEl.textContent = '';
      errMsgEl.classList.add('hidden');

      const outcome = selectEl.value;
      const reason = reasonInput.value;

      submitBtn.disabled = true;
      submitBtn.textContent = 'Submitting…';
      try {
        const resp = await fetch(`${API_BASE_URL}/admin/disputes/${orderId}/adjudicate`, {
          method: 'POST',
          headers: getAuthHeaders(),
          body: JSON.stringify({ outcome, reason })
        });
        const resData = await resp.json().catch(() => null);

        if (handleAuthOrRoleError(resp.status, resData)) return;

        if (resp.ok && resData && resData.success) {
          const outcomeLabel = outcome === 'release' ? 'released to farmer' : 'refunded to buyer';
          showToast(`Order ${item.order_number || `#${orderId}`} adjudicated (${outcomeLabel}).`, 'success');
          await fetchDisputes();
        } else {
          const exactErr = (resData && resData.error) ? resData.error : 'Unable to adjudicate disputed order.';
          errMsgEl.textContent = exactErr;
          errMsgEl.classList.remove('hidden');
          showPageAlert(exactErr);
          showToast(exactErr, 'error');
        }
      } catch (err) {
        console.error('Adjudication request error:', err);
        const netErr = 'Network error while submitting adjudication.';
        errMsgEl.textContent = netErr;
        errMsgEl.classList.remove('hidden');
        showToast(netErr, 'error');
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = 'Submit Ruling';
      }
    });

    form.appendChild(selectEl);
    form.appendChild(reasonInput);
    form.appendChild(errMsgEl);
    form.appendChild(submitBtn);
    actionTd.appendChild(form);
    tr.appendChild(actionTd);

    disputesTableBody.appendChild(tr);
  });
}

// =========================================================================
// 6. ORCHESTRATION & EVENTS
// =========================================================================
document.addEventListener('DOMContentLoaded', () => {
  initProfileHeader();
  fetchDisputes();

  if (refreshDisputesBtn) {
    refreshDisputesBtn.addEventListener('click', () => fetchDisputes());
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
