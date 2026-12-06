/**
 * AgriGrid — Transporter Console Controller (Increment 3 — Phase 2, Task 2.3)
 * Handles Open Jobs dispatch board, My Deliveries lifecycle (claim -> pickup -> deliver),
 * and expandable Delivery Detail with read-only Leaflet warehouse mini-map.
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
} else if (currentUser && currentUser.role !== 'transporter') {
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
const headerTransporterName = document.getElementById('headerTransporterName');
const headerRoleBadge = document.getElementById('headerRoleBadge');
const headerUsername = document.getElementById('headerUsername');
const userAvatar = document.getElementById('userAvatar');
const logoutBtn = document.getElementById('logoutBtn');
const refreshConsoleBtn = document.getElementById('refreshConsoleBtn');
const toastContainer = document.getElementById('toastContainer');
const verificationBanner = document.getElementById('verificationBanner');
const verificationBannerBadge = document.getElementById('verificationBannerBadge');
const verificationBannerText = document.getElementById('verificationBannerText');

// Metric Cards
const statOpenJobs = document.getElementById('statOpenJobs');
const statAssigned = document.getElementById('statAssigned');
const statPickedUp = document.getElementById('statPickedUp');
const statDelivered = document.getElementById('statDelivered');

// Open Jobs Section
const openJobsTableBody = document.getElementById('openJobsTableBody');
const openJobsEmpty = document.getElementById('openJobsEmpty');
const openJobsLoading = document.getElementById('openJobsLoading');
const openJobsCountBadge = document.getElementById('openJobsCountBadge');
const openJobsPaginationInfo = document.getElementById('openJobsPaginationInfo');
const openJobsPageIndicator = document.getElementById('openJobsPageIndicator');
const openJobsPrevBtn = document.getElementById('openJobsPrevBtn');
const openJobsNextBtn = document.getElementById('openJobsNextBtn');

// My Deliveries Section
const deliveriesTableBody = document.getElementById('deliveriesTableBody');
const deliveriesEmpty = document.getElementById('deliveriesEmpty');
const deliveriesLoading = document.getElementById('deliveriesLoading');
const deliveriesCountBadge = document.getElementById('deliveriesCountBadge');
const deliveriesPaginationInfo = document.getElementById('deliveriesPaginationInfo');
const deliveriesPageIndicator = document.getElementById('deliveriesPageIndicator');
const deliveriesPrevBtn = document.getElementById('deliveriesPrevBtn');
const deliveriesNextBtn = document.getElementById('deliveriesNextBtn');

const deliveryChipAll = document.getElementById('deliveryChipAll');
const deliveryChipAssigned = document.getElementById('deliveryChipAssigned');
const deliveryChipPickedUp = document.getElementById('deliveryChipPickedUp');
const deliveryChipDelivered = document.getElementById('deliveryChipDelivered');
const deliveryChipCancelled = document.getElementById('deliveryChipCancelled');

const deliveryChips = [
  deliveryChipAll,
  deliveryChipAssigned,
  deliveryChipPickedUp,
  deliveryChipDelivered,
  deliveryChipCancelled
];

// Reusable Confirmation Modal
const orderActionModal = document.getElementById('orderActionModal');
const orderActionModalTitle = document.getElementById('orderActionModalTitle');
const orderActionModalAlert = document.getElementById('orderActionModalAlert');
const orderActionModalMessage = document.getElementById('orderActionModalMessage');
const deliveryNoteWrap = document.getElementById('deliveryNoteWrap');
const deliveryNoteInput = document.getElementById('deliveryNoteInput');
const closeOrderActionModalBtn = document.getElementById('closeOrderActionModalBtn');
const cancelOrderActionBtn = document.getElementById('cancelOrderActionBtn');
const confirmOrderActionBtn = document.getElementById('confirmOrderActionBtn');

// =========================================================================
// 3. STATE
// =========================================================================
let openJobsPage = 1;
const openJobsLimit = 20;
let openJobsTotal = 0;
let openJobsTotalPages = 1;

let deliveriesPage = 1;
const deliveriesLimit = 20;
let deliveriesTotal = 0;
let deliveriesTotalPages = 1;
let currentDeliveryStatus = '';

let expandedOrderId = null;
let activeDetailMapInstance = null;

let pendingActionHandler = null;
let actionHasDeliveryNote = false;
let isActionSubmitting = false;

// =========================================================================
// 4. UTILITIES & SHARED TOAST / MODAL HELPERS
// =========================================================================
function formatTimestamp(isoStr) {
  if (!isoStr) return '—';
  const raw = String(isoStr);
  if (raw.length >= 16) {
    return `${raw.replace('T', ' ').substring(0, 16)} UTC`;
  }
  return raw;
}

function getDeliveryStatusClass(deliveryStatus) {
  if (deliveryStatus === 'Assigned') return 'escrow-funded';
  if (deliveryStatus === 'Picked_Up') return 'in-transit';
  if (deliveryStatus === 'Delivered') return 'delivered';
  if (deliveryStatus === 'Cancelled') return 'cancelled';
  return 'active';
}

function getCropEmoji(cropName) {
  const map = {
    wheat: '🌾',
    rice: '🌾',
    tomato: '🍅',
    potato: '🥔',
    cotton: '🌱',
    maize: '🌽',
    corn: '🌽',
    sugarcane: '🎋'
  };
  return map[(cropName || '').toLowerCase()] || '🌱';
}

function createTextElement(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined && text !== null) el.textContent = String(text);
  return el;
}

function showToast(message, type = 'info') {
  if (!toastContainer) return;

  const toast = document.createElement('div');
  const toastClass = type === 'error' ? 'toast-banner toast-error' : 'toast-banner toast-success';
  toast.className = toastClass;
  toast.setAttribute('role', 'alert');

  const content = document.createElement('div');
  content.className = 'toast-content';

  const textEl = document.createElement('div');
  textEl.className = 'toast-text';
  textEl.textContent = message;
  content.appendChild(textEl);

  const dismissBtn = document.createElement('button');
  dismissBtn.type = 'button';
  dismissBtn.className = 'toast-dismiss';
  dismissBtn.setAttribute('aria-label', 'Dismiss notification');
  dismissBtn.textContent = '×';
  dismissBtn.addEventListener('click', () => toast.remove());

  toast.appendChild(content);
  toast.appendChild(dismissBtn);
  toastContainer.appendChild(toast);

  setTimeout(() => {
    if (toast.parentElement) toast.remove();
  }, 4500);
}

function handleAuthFailure(statusCode) {
  if (statusCode === 401) {
    showToast('Session expired. Please log in again.', 'error');
    sessionStorage.removeItem('agrigrid_token');
    sessionStorage.removeItem('agrigrid_user');
    setTimeout(() => window.location.replace('index.html'), 1000);
    return true;
  }
  return false;
}

function closeOrderActionModal() {
  if (!orderActionModal) return;
  orderActionModal.classList.add('hidden');
  if (orderActionModalAlert) {
    orderActionModalAlert.classList.add('hidden');
    orderActionModalAlert.textContent = '';
  }
  if (deliveryNoteWrap) deliveryNoteWrap.classList.add('hidden');
  if (deliveryNoteInput) deliveryNoteInput.value = '';
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.disabled = false;
    confirmOrderActionBtn.textContent = 'Confirm';
    confirmOrderActionBtn.className = 'btn small';
  }
  pendingActionHandler = null;
  actionHasDeliveryNote = false;
  isActionSubmitting = false;
}

function openOrderActionModal({ title, message, showDeliveryNote = false, confirmLabel = 'Confirm', confirmClass = 'btn small', onAction }) {
  if (!orderActionModal) return;
  pendingActionHandler = onAction;
  actionHasDeliveryNote = showDeliveryNote;
  isActionSubmitting = false;

  if (orderActionModalTitle) orderActionModalTitle.textContent = title;
  if (orderActionModalMessage) orderActionModalMessage.textContent = message;
  if (orderActionModalAlert) {
    orderActionModalAlert.classList.add('hidden');
    orderActionModalAlert.textContent = '';
  }
  if (deliveryNoteWrap) {
    deliveryNoteWrap.classList.toggle('hidden', !showDeliveryNote);
  }
  if (deliveryNoteInput) {
    deliveryNoteInput.value = '';
  }
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.disabled = false;
    confirmOrderActionBtn.textContent = confirmLabel;
    confirmOrderActionBtn.className = confirmClass;
  }

  orderActionModal.classList.remove('hidden');
  if (showDeliveryNote && deliveryNoteInput) {
    deliveryNoteInput.focus();
  } else if (confirmOrderActionBtn) {
    confirmOrderActionBtn.focus();
  }
}

async function submitOrderActionModal() {
  if (isActionSubmitting || typeof pendingActionHandler !== 'function') return;

  let deliveryNote = '';
  if (actionHasDeliveryNote && deliveryNoteInput) {
    deliveryNote = deliveryNoteInput.value.trim();
    if (deliveryNote.length > 500) {
      if (orderActionModalAlert) {
        orderActionModalAlert.textContent = 'Delivery note must be 500 characters or fewer.';
        orderActionModalAlert.classList.remove('hidden');
      }
      deliveryNoteInput.focus();
      return;
    }
  }

  const handler = pendingActionHandler;
  isActionSubmitting = true;
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.disabled = true;
    confirmOrderActionBtn.textContent = 'Processing...';
  }

  try {
    await handler(deliveryNote);
  } finally {
    closeOrderActionModal();
  }
}

// =========================================================================
// 5. IDENTITY & SUMMARY COUNTS
// =========================================================================
function initProfileHeader() {
  if (!currentUser) return;
  const username = currentUser.username || 'Transporter';
  if (headerTransporterName) headerTransporterName.textContent = username;
  if (headerRoleBadge) headerRoleBadge.textContent = 'Transporter';
  if (headerUsername) headerUsername.textContent = currentUser.email || 'Logistics Fleet';
  if (userAvatar) userAvatar.textContent = username.charAt(0).toUpperCase();
}

function renderVerificationBanner(verificationStatus, rejectionReason) {
  if (!verificationBanner || !verificationBannerText) return;

  if (verificationStatus === 'pending') {
    verificationBanner.style.background = 'var(--gold-soft)';
    verificationBanner.style.borderColor = 'var(--gold)';
    verificationBanner.style.color = 'var(--ink)';
    if (verificationBannerBadge) {
      verificationBannerBadge.className = 'status escrow-funded';
      verificationBannerBadge.textContent = 'Pending Verification';
    }
    verificationBannerText.textContent = 'Your account is pending verification. You can browse jobs, but claiming is enabled once a compliance officer verifies your details.';
    verificationBanner.classList.remove('hidden');
  } else if (verificationStatus === 'rejected') {
    verificationBanner.style.background = '';
    verificationBanner.style.borderColor = '';
    verificationBanner.style.color = '';
    if (verificationBannerBadge) {
      verificationBannerBadge.className = 'status disputed';
      verificationBannerBadge.textContent = 'Verification Rejected';
    }
    const reasonSuffix = rejectionReason ? ` Reason: ${rejectionReason}` : '';
    verificationBannerText.textContent = `Your transporter verification was rejected.${reasonSuffix}`;
    verificationBanner.classList.remove('hidden');
  } else {
    verificationBannerText.textContent = '';
    verificationBanner.classList.add('hidden');
  }
}

async function fetchStatusTotal(status) {
  const resp = await fetch(`${API_BASE_URL}/logistics/assigned?status=${encodeURIComponent(status)}&page=1&limit=1`, {
    method: 'GET',
    headers: getAuthHeaders()
  });
  if (handleAuthFailure(resp.status)) return 0;
  const resData = await resp.json().catch(() => null);
  if (resp.ok && resData && resData.success) {
    return Number(resData.total ?? 0);
  }
  return 0;
}

async function fetchDashboardSummary() {
  let summaryFromDashboard = null;
  try {
    const dashResp = await fetch(`${BASE_ORIGIN}/dashboard/transporter`, {
      method: 'GET',
      headers: getAuthHeaders()
    });
    if (handleAuthFailure(dashResp.status)) return;
    const dashData = await dashResp.json().catch(() => null);
    if (dashResp.ok && dashData && dashData.success && dashData.data) {
      summaryFromDashboard = dashData.data;
      renderVerificationBanner(
        summaryFromDashboard.verification_status,
        summaryFromDashboard.rejection_reason
      );
    }
  } catch (err) {
    console.warn('Unable to reach /dashboard/transporter summary:', err);
  }

  try {
    if (summaryFromDashboard) {
      if (statOpenJobs) statOpenJobs.textContent = String(summaryFromDashboard.open_jobs_count ?? 0);
      if (statAssigned) statAssigned.textContent = String(summaryFromDashboard.assigned_count ?? 0);
      if (statPickedUp) statPickedUp.textContent = String(summaryFromDashboard.picked_up_count ?? 0);
      if (statDelivered) statDelivered.textContent = String(summaryFromDashboard.delivered_count ?? 0);
      return;
    }

    const [jobsResp, assignedCnt, pickedUpCnt, deliveredCnt] = await Promise.all([
      fetch(`${API_BASE_URL}/logistics/jobs?page=1&limit=1`, {
        method: 'GET',
        headers: getAuthHeaders()
      }),
      fetchStatusTotal('Assigned'),
      fetchStatusTotal('Picked_Up'),
      fetchStatusTotal('Delivered')
    ]);
    if (handleAuthFailure(jobsResp.status)) return;
    const jobsData = await jobsResp.json().catch(() => null);
    const openCnt = (jobsResp.ok && jobsData && jobsData.success) ? Number(jobsData.total ?? 0) : 0;

    if (statOpenJobs) statOpenJobs.textContent = String(openCnt);
    if (statAssigned) statAssigned.textContent = String(assignedCnt);
    if (statPickedUp) statPickedUp.textContent = String(pickedUpCnt);
    if (statDelivered) statDelivered.textContent = String(deliveredCnt);
  } catch (err) {
    console.error('Fetch transporter summary error:', err);
  }
}

// =========================================================================
// 6. SECTION 1: OPEN JOBS (GET /api/logistics/jobs)
// =========================================================================
async function fetchOpenJobs(page = 1) {
  if (!openJobsTableBody) return;
  openJobsPage = page;
  if (openJobsLoading) openJobsLoading.classList.remove('hidden');
  if (openJobsEmpty) openJobsEmpty.classList.add('hidden');

  try {
    const url = `${API_BASE_URL}/logistics/jobs?page=${page}&limit=${openJobsLimit}`;
    const resp = await fetch(url, {
      method: 'GET',
      headers: getAuthHeaders()
    });
    if (handleAuthFailure(resp.status)) return;

    const resData = await resp.json().catch(() => null);
    if (resp.ok && resData && resData.success) {
      const jobs = resData.data || [];
      openJobsTotal = resData.total !== undefined ? resData.total : jobs.length;
      openJobsTotalPages = Math.max(1, Math.ceil(openJobsTotal / openJobsLimit));
      renderOpenJobsTable(jobs);
      updateOpenJobsPagination();
    } else {
      showToast(resData?.error || 'Failed to load open jobs.', 'error');
      openJobsTotal = 0;
      renderOpenJobsTable([]);
      updateOpenJobsPagination();
    }
  } catch (err) {
    console.error('Load open jobs error:', err);
    showToast(`Network error reaching ${API_BASE_URL}. Ensure backend is active.`, 'error');
    openJobsTotal = 0;
    renderOpenJobsTable([]);
    updateOpenJobsPagination();
  } finally {
    if (openJobsLoading) openJobsLoading.classList.add('hidden');
  }
}

function renderOpenJobsTable(jobs) {
  if (!openJobsTableBody) return;
  openJobsTableBody.textContent = '';

  if (openJobsCountBadge) {
    openJobsCountBadge.textContent = `${openJobsTotal} ${openJobsTotal === 1 ? 'Job' : 'Jobs'}`;
  }

  if (!jobs || jobs.length === 0) {
    if (openJobsEmpty) openJobsEmpty.classList.remove('hidden');
    return;
  }
  if (openJobsEmpty) openJobsEmpty.classList.add('hidden');

  jobs.forEach((job) => {
    const tr = document.createElement('tr');

    const orderNumCell = createTextElement('td', 'cell-id mono', job.order_number || `ORD-${job.order_id}`);
    tr.appendChild(orderNumCell);

    const cropCell = document.createElement('td');
    const cropWrap = createTextElement('div', 'cell-crop');
    cropWrap.appendChild(createTextElement('span', 'crop-icon', getCropEmoji(job.crop_name)));
    cropWrap.appendChild(createTextElement('div', 'crop-name', job.crop_name || 'Crop'));
    cropCell.appendChild(cropWrap);
    tr.appendChild(cropCell);

    const qtyCell = document.createElement('td');
    const qtyNum = parseFloat(job.ordered_quantity_kg) || 0;
    qtyCell.appendChild(createTextElement('span', 'cell-value', Math.round(qtyNum).toLocaleString('en-US')));
    qtyCell.appendChild(document.createTextNode(' '));
    qtyCell.appendChild(createTextElement('span', 'cell-unit', 'kg'));
    tr.appendChild(qtyCell);

    const destText = job.destination_warehouse || '—';
    const destCell = createTextElement('td', 'cell-date', destText);
    destCell.title = destText;
    tr.appendChild(destCell);

    const maxTempText = job.max_temperature_celsius !== null && job.max_temperature_celsius !== undefined
      ? `${parseFloat(job.max_temperature_celsius).toFixed(1)}°C`
      : '—';
    tr.appendChild(createTextElement('td', 'mono cell-date', maxTempText));

    tr.appendChild(createTextElement('td', 'crop-name', job.farmer_name || 'Farmer'));

    const actionCell = createTextElement('td', 'cell-actions');
    const actionGroup = createTextElement('div', 'action-group');
    const claimBtn = createTextElement('button', 'btn-order-action confirm', 'Claim Job');
    claimBtn.type = 'button';
    claimBtn.addEventListener('click', () => handleClaimJob(job));
    actionGroup.appendChild(claimBtn);
    actionCell.appendChild(actionGroup);
    tr.appendChild(actionCell);

    openJobsTableBody.appendChild(tr);
  });
}

function updateOpenJobsPagination() {
  if (openJobsPaginationInfo) {
    const start = openJobsTotal === 0 ? 0 : (openJobsPage - 1) * openJobsLimit + 1;
    const end = Math.min(openJobsPage * openJobsLimit, openJobsTotal);
    openJobsPaginationInfo.textContent = `Showing ${start} to ${end} of ${openJobsTotal} jobs`;
  }
  if (openJobsPageIndicator) {
    openJobsPageIndicator.textContent = `Page ${openJobsPage} of ${openJobsTotalPages}`;
  }
  if (openJobsPrevBtn) openJobsPrevBtn.disabled = openJobsPage <= 1;
  if (openJobsNextBtn) openJobsNextBtn.disabled = openJobsPage >= openJobsTotalPages;
}

function handleClaimJob(job) {
  const orderId = job.order_id;
  const orderLabel = job.order_number || `ORD-${orderId}`;
  openOrderActionModal({
    title: 'Claim Dispatch Job',
    message: `Claim dispatch ${orderLabel} (${job.crop_name || 'Crop'}, ${Math.round(parseFloat(job.ordered_quantity_kg) || 0)} kg) to ${job.destination_warehouse || 'destination warehouse'}?`,
    confirmLabel: 'Claim Job',
    confirmClass: 'btn small',
    onAction: async () => {
      try {
        const resp = await fetch(`${API_BASE_URL}/logistics/orders/${orderId}/claim`, {
          method: 'POST',
          headers: getAuthHeaders()
        });
        if (handleAuthFailure(resp.status)) return;

        const resData = await resp.json().catch(() => null);
        if (resp.ok && resData && resData.success) {
          showToast(resData.message || `Dispatch ${orderLabel} claimed successfully.`, 'success');
        } else {
          showToast(resData?.error || 'Unable to claim dispatch job.', 'error');
        }
      } catch (err) {
        console.error('Claim job error:', err);
        showToast('Network error while claiming job.', 'error');
      } finally {
        await refreshAllData();
      }
    }
  });
}

// =========================================================================
// 7. SECTION 2: MY DELIVERIES & EXPANDABLE DETAIL + MINI-MAP
// =========================================================================
function destroyActiveDetailMap() {
  if (activeDetailMapInstance) {
    try {
      activeDetailMapInstance.remove();
    } catch (e) {
      // Ignore cleanup errors if element already detached
    }
    activeDetailMapInstance = null;
  }
}

async function fetchAssignedDeliveries(page = 1) {
  if (!deliveriesTableBody) return;
  deliveriesPage = page;
  if (deliveriesLoading) deliveriesLoading.classList.remove('hidden');
  if (deliveriesEmpty) deliveriesEmpty.classList.add('hidden');

  destroyActiveDetailMap();
  expandedOrderId = null;

  try {
    let url = `${API_BASE_URL}/logistics/assigned?page=${page}&limit=${deliveriesLimit}`;
    if (currentDeliveryStatus) {
      url += `&status=${encodeURIComponent(currentDeliveryStatus)}`;
    }

    const resp = await fetch(url, {
      method: 'GET',
      headers: getAuthHeaders()
    });
    if (handleAuthFailure(resp.status)) return;

    const resData = await resp.json().catch(() => null);
    if (resp.ok && resData && resData.success) {
      const deliveries = resData.data || [];
      deliveriesTotal = resData.total !== undefined ? resData.total : deliveries.length;
      deliveriesTotalPages = Math.max(1, Math.ceil(deliveriesTotal / deliveriesLimit));
      renderDeliveriesTable(deliveries);
      updateDeliveriesPagination();
    } else {
      showToast(resData?.error || 'Failed to load assigned deliveries.', 'error');
      deliveriesTotal = 0;
      renderDeliveriesTable([]);
      updateDeliveriesPagination();
    }
  } catch (err) {
    console.error('Load deliveries error:', err);
    showToast(`Network error reaching ${API_BASE_URL}. Ensure backend is active.`, 'error');
    deliveriesTotal = 0;
    renderDeliveriesTable([]);
    updateDeliveriesPagination();
  } finally {
    if (deliveriesLoading) deliveriesLoading.classList.add('hidden');
  }
}

function renderDeliveriesTable(deliveries) {
  if (!deliveriesTableBody) return;
  destroyActiveDetailMap();
  deliveriesTableBody.textContent = '';

  if (deliveriesCountBadge) {
    deliveriesCountBadge.textContent = `${deliveriesTotal} ${deliveriesTotal === 1 ? 'Delivery' : 'Deliveries'}`;
  }

  if (!deliveries || deliveries.length === 0) {
    if (deliveriesEmpty) deliveriesEmpty.classList.remove('hidden');
    return;
  }
  if (deliveriesEmpty) deliveriesEmpty.classList.add('hidden');

  deliveries.forEach((del) => {
    const orderId = del.order_id;
    const orderLabel = del.order_number || `ORD-${orderId}`;
    const deliveryStatus = del.delivery_status || 'Assigned';

    const tr = document.createElement('tr');

    tr.appendChild(createTextElement('td', 'cell-id mono', orderLabel));

    const cropCell = document.createElement('td');
    const cropTitle = createTextElement('div', 'crop-name', del.crop_name || 'Crop');
    const qtyNum = parseFloat(del.ordered_quantity_kg) || 0;
    const qtySub = createTextElement('div', 'cell-batch', `${Math.round(qtyNum).toLocaleString('en-US')} kg · Farmer: ${del.farmer_name || '—'}`);
    cropCell.appendChild(cropTitle);
    cropCell.appendChild(qtySub);
    tr.appendChild(cropCell);

    const destCell = createTextElement('td', 'cell-date', del.destination_warehouse || '—');
    destCell.title = del.destination_warehouse || '';
    tr.appendChild(destCell);

    const statusCell = document.createElement('td');
    const badge = createTextElement('span', `status ${getDeliveryStatusClass(deliveryStatus)}`, deliveryStatus);
    statusCell.appendChild(badge);
    const rowBreached = Boolean(del.temperature_summary && del.temperature_summary.breach);
    const breachRowBadge = createTextElement(
      'span',
      `status disputed${rowBreached ? '' : ' hidden'}`,
      'Temp Breach'
    );
    breachRowBadge.style.marginTop = '4px';
    breachRowBadge.style.display = rowBreached ? '' : undefined;
    statusCell.appendChild(document.createElement('br'));
    statusCell.appendChild(breachRowBadge);
    tr.appendChild(statusCell);

    tr.appendChild(createTextElement('td', 'cell-date mono', formatTimestamp(del.picked_up_at)));
    tr.appendChild(createTextElement('td', 'cell-date mono', formatTimestamp(del.delivered_at)));

    // Task 3.2: Inline Temperature Entry Controls per Delivery Row
    const tempCell = document.createElement('td');
    const tempWrap = createTextElement('div', 'action-group');
    tempWrap.style.justifyContent = 'flex-start';
    tempWrap.style.flexWrap = 'nowrap';

    const tempInput = document.createElement('input');
    tempInput.type = 'number';
    tempInput.step = '0.1';
    tempInput.placeholder = '°C';
    tempInput.setAttribute('aria-label', `Temperature Celsius for ${orderLabel}`);
    tempInput.className = 'mono';
    tempInput.style.width = '72px';
    tempInput.style.minHeight = '32px';
    tempInput.style.padding = '4px 8px';
    tempInput.style.borderRadius = '8px';
    tempInput.style.border = '1px solid var(--line)';
    tempInput.style.background = 'var(--paper)';
    tempInput.style.color = 'var(--ink)';
    tempInput.style.fontSize = '12.5px';

    const checkpointSelect = document.createElement('select');
    checkpointSelect.setAttribute('aria-label', `Checkpoint for ${orderLabel}`);
    checkpointSelect.style.minHeight = '32px';
    checkpointSelect.style.padding = '4px 8px';
    checkpointSelect.style.borderRadius = '8px';
    checkpointSelect.style.border = '1px solid var(--line)';
    checkpointSelect.style.background = 'var(--paper)';
    checkpointSelect.style.color = 'var(--ink)';
    checkpointSelect.style.fontSize = '12.5px';

    [
      { value: 'pickup', label: 'pickup' },
      { value: 'mid_route', label: 'mid_route' },
      { value: 'delivery', label: 'delivery' }
    ].forEach((optDef) => {
      const opt = document.createElement('option');
      opt.value = optDef.value;
      opt.textContent = optDef.label;
      checkpointSelect.appendChild(opt);
    });
    if (deliveryStatus === 'Delivered') {
      checkpointSelect.value = 'delivery';
    } else if (deliveryStatus === 'Picked_Up') {
      checkpointSelect.value = 'mid_route';
    } else {
      checkpointSelect.value = 'pickup';
    }

    const logTempBtn = createTextElement('button', 'btn-order-action', 'Log Temperature');
    logTempBtn.type = 'button';
    logTempBtn.addEventListener('click', () => handleLogTemperature(del, tempInput, checkpointSelect, logTempBtn));

    tempWrap.appendChild(tempInput);
    tempWrap.appendChild(checkpointSelect);
    tempWrap.appendChild(logTempBtn);
    tempCell.appendChild(tempWrap);
    tr.appendChild(tempCell);

    const actionCell = createTextElement('td', 'cell-actions');
    const actionGroup = createTextElement('div', 'action-group');

    // Only the valid next transition button is rendered
    if (deliveryStatus === 'Assigned') {
      const pickupBtn = createTextElement('button', 'btn-order-action confirm', 'Confirm Pickup');
      pickupBtn.type = 'button';
      pickupBtn.addEventListener('click', () => handleConfirmPickup(del));
      actionGroup.appendChild(pickupBtn);
    } else if (deliveryStatus === 'Picked_Up') {
      const deliverBtn = createTextElement('button', 'btn-order-action confirm', 'Confirm Delivery');
      deliverBtn.type = 'button';
      deliverBtn.addEventListener('click', () => handleConfirmDelivery(del));
      actionGroup.appendChild(deliverBtn);
    }

    const detailBtn = createTextElement('button', 'btn-order-action', 'Details');
    detailBtn.type = 'button';
    detailBtn.setAttribute('aria-expanded', 'false');
    actionGroup.appendChild(detailBtn);

    actionCell.appendChild(actionGroup);
    tr.appendChild(actionCell);

    // Detail expansion row directly underneath this delivery row
    const detailTr = document.createElement('tr');
    detailTr.className = 'hidden';
    detailTr.dataset.detailRow = 'true';
    detailTr.dataset.orderId = String(orderId);
    const detailTd = document.createElement('td');
    detailTd.colSpan = 8;
    detailTr.appendChild(detailTd);

    detailBtn.addEventListener('click', () => toggleDeliveryDetail(del, detailTr, detailTd, detailBtn));

    deliveriesTableBody.appendChild(tr);
    deliveriesTableBody.appendChild(detailTr);
  });
}

function updateDeliveriesPagination() {
  if (deliveriesPaginationInfo) {
    const start = deliveriesTotal === 0 ? 0 : (deliveriesPage - 1) * deliveriesLimit + 1;
    const end = Math.min(deliveriesPage * deliveriesLimit, deliveriesTotal);
    deliveriesPaginationInfo.textContent = `Showing ${start} to ${end} of ${deliveriesTotal} deliveries`;
  }
  if (deliveriesPageIndicator) {
    deliveriesPageIndicator.textContent = `Page ${deliveriesPage} of ${deliveriesTotalPages}`;
  }
  if (deliveriesPrevBtn) deliveriesPrevBtn.disabled = deliveriesPage <= 1;
  if (deliveriesNextBtn) deliveriesNextBtn.disabled = deliveriesPage >= deliveriesTotalPages;
}

function handleConfirmPickup(del) {
  const orderId = del.order_id;
  const orderLabel = del.order_number || `ORD-${orderId}`;
  openOrderActionModal({
    title: 'Confirm Pickup',
    message: `Confirm pickup for ${orderLabel} (${del.crop_name || 'Crop'})? Order status will transition to In_Transit.`,
    confirmLabel: 'Confirm Pickup',
    confirmClass: 'btn small',
    onAction: async () => {
      try {
        const resp = await fetch(`${API_BASE_URL}/logistics/orders/${orderId}/pickup`, {
          method: 'POST',
          headers: getAuthHeaders()
        });
        if (handleAuthFailure(resp.status)) return;

        const resData = await resp.json().catch(() => null);
        if (resp.ok && resData && resData.success) {
          showToast(resData.message || `Pickup confirmed for ${orderLabel}.`, 'success');
        } else {
          showToast(resData?.error || 'Unable to confirm pickup.', 'error');
        }
      } catch (err) {
        console.error('Confirm pickup error:', err);
        showToast('Network error while confirming pickup.', 'error');
      } finally {
        await refreshAllData();
      }
    }
  });
}

function handleConfirmDelivery(del) {
  const orderId = del.order_id;
  const orderLabel = del.order_number || `ORD-${orderId}`;
  openOrderActionModal({
    title: 'Confirm Warehouse Delivery',
    message: `Confirm delivery of ${orderLabel} at ${del.destination_warehouse || 'buyer warehouse'}? Order status will transition to Delivered for buyer inspection.`,
    showDeliveryNote: true,
    confirmLabel: 'Confirm Delivery',
    confirmClass: 'btn small',
    onAction: async (deliveryNote) => {
      try {
        const payload = deliveryNote ? { delivery_note: deliveryNote } : {};
        const resp = await fetch(`${API_BASE_URL}/logistics/orders/${orderId}/deliver`, {
          method: 'POST',
          headers: getAuthHeaders(),
          body: JSON.stringify(payload)
        });
        if (handleAuthFailure(resp.status)) return;

        const resData = await resp.json().catch(() => null);
        if (resp.ok && resData && resData.success) {
          showToast(resData.message || `Delivery confirmed for ${orderLabel}.`, 'success');
        } else {
          showToast(resData?.error || 'Unable to confirm delivery.', 'error');
        }
      } catch (err) {
        console.error('Confirm delivery error:', err);
        showToast('Network error while confirming delivery.', 'error');
      } finally {
        await refreshAllData();
      }
    }
  });
}

async function handleLogTemperature(del, tempInput, checkpointSelect, logTempBtn) {
  const orderId = del.order_id;
  const orderLabel = del.order_number || `ORD-${orderId}`;
  const rawVal = tempInput ? tempInput.value.trim() : '';
  const checkpoint = checkpointSelect ? checkpointSelect.value : '';
  const temperatureC = rawVal === '' ? null : Number(rawVal);

  if (logTempBtn) {
    logTempBtn.disabled = true;
    logTempBtn.textContent = 'Logging...';
  }

  try {
    const resp = await fetch(`${API_BASE_URL}/logistics/orders/${orderId}/temperature`, {
      method: 'POST',
      headers: getAuthHeaders(),
      body: JSON.stringify({
        temperature_c: temperatureC,
        checkpoint
      })
    });
    if (handleAuthFailure(resp.status)) return;

    const resData = await resp.json().catch(() => null);
    if (resp.ok && resData && resData.success && resData.data) {
      const logged = resData.data;
      if (tempInput) tempInput.value = '';
      if (logged.breach) {
        showToast(
          `Logged ${Number(logged.temperature_c).toFixed(1)}°C (${logged.checkpoint}) for ${orderLabel} — COLD-CHAIN BREACH!`,
          'error'
        );
      } else {
        showToast(
          `Logged ${Number(logged.temperature_c).toFixed(1)}°C (${logged.checkpoint}) for ${orderLabel}.`,
          'success'
        );
      }

      const wasOpenId = expandedOrderId;
      await refreshAllData();
      if (wasOpenId === orderId && deliveriesTableBody) {
        const reopenedDetailTr = deliveriesTableBody.querySelector(`tr[data-detail-row="true"][data-order-id="${orderId}"]`);
        const parentTr = reopenedDetailTr ? reopenedDetailTr.previousElementSibling : null;
        const reopenedDetailBtn = parentTr
          ? Array.from(parentTr.querySelectorAll('button')).find((b) => b.textContent === 'Details')
          : null;
        if (reopenedDetailTr && reopenedDetailBtn) {
          await toggleDeliveryDetail(del, reopenedDetailTr, reopenedDetailTr.firstElementChild, reopenedDetailBtn);
        }
      }
    } else {
      showToast(resData?.error || 'Unable to log temperature reading.', 'error');
    }
  } catch (err) {
    console.error('Log temperature error:', err);
    showToast('Network error while logging temperature.', 'error');
  } finally {
    if (logTempBtn) {
      logTempBtn.disabled = false;
      logTempBtn.textContent = 'Log Temperature';
    }
  }
}

async function toggleDeliveryDetail(del, detailTr, detailTd, detailBtn) {
  const orderId = del.order_id;
  const wasExpanded = expandedOrderId === orderId && !detailTr.classList.contains('hidden');

  // Collapse any open detail row first
  destroyActiveDetailMap();
  if (deliveriesTableBody) {
    deliveriesTableBody.querySelectorAll('tr[data-detail-row="true"]').forEach((row) => {
      if (row !== detailTr) {
        row.classList.add('hidden');
        if (row.firstElementChild) row.firstElementChild.textContent = '';
      }
    });
    deliveriesTableBody.querySelectorAll('button[aria-expanded="true"]').forEach((btn) => {
      btn.setAttribute('aria-expanded', 'false');
      btn.textContent = 'Details';
    });
  }

  if (wasExpanded) {
    detailTr.classList.add('hidden');
    detailTd.textContent = '';
    expandedOrderId = null;
    return;
  }

  expandedOrderId = orderId;
  detailBtn.setAttribute('aria-expanded', 'true');
  detailBtn.textContent = 'Hide Details';
  detailTr.classList.remove('hidden');

  detailTd.textContent = '';
  const loadingBox = createTextElement('div', 'table-loading');
  loadingBox.style.padding = '16px';
  loadingBox.appendChild(createTextElement('div', 'loading-spinner'));
  loadingBox.appendChild(createTextElement('p', '', 'Loading delivery manifest, cold-chain log & destination GPS…'));
  detailTd.appendChild(loadingBox);

  try {
    const [detailResp, tempResp] = await Promise.all([
      fetch(`${API_BASE_URL}/logistics/orders/${orderId}`, {
        method: 'GET',
        headers: getAuthHeaders()
      }),
      fetch(`${API_BASE_URL}/logistics/orders/${orderId}/temperature`, {
        method: 'GET',
        headers: getAuthHeaders()
      })
    ]);
    if (handleAuthFailure(detailResp.status) || handleAuthFailure(tempResp.status)) return;

    const [detailResData, tempResData] = await Promise.all([
      detailResp.json().catch(() => null),
      tempResp.json().catch(() => null)
    ]);
    if (expandedOrderId !== orderId) return; // Stale request guard

    if (!detailResp.ok || !detailResData || !detailResData.success || !detailResData.data) {
      detailTd.textContent = '';
      detailTd.appendChild(createTextElement('div', 'modal-alert', detailResData?.error || 'Failed to load delivery details.'));
      return;
    }

    const tempData = (tempResp.ok && tempResData && tempResData.success && tempResData.data)
      ? tempResData.data
      : null;

    renderDeliveryDetailPanel(detailTd, detailResData.data, tempData);
  } catch (err) {
    console.error('Delivery detail error:', err);
    detailTd.textContent = '';
    detailTd.appendChild(createTextElement('div', 'modal-alert', 'Network error loading delivery details.'));
  }
}

function addDetailItem(grid, label, value, extraValueClass = '') {
  const item = createTextElement('div', 'forecast-detail-item');
  item.appendChild(createTextElement('div', 'f-lbl', label));
  item.appendChild(createTextElement('div', extraValueClass ? `f-val ${extraValueClass}` : 'f-val', value || '—'));
  grid.appendChild(item);
}

function renderDeliveryDetailPanel(container, detail, tempData) {
  container.textContent = '';

  const card = createTextElement('div', 'forecast-hero-card');
  card.style.margin = '6px 0';

  const head = createTextElement('div', 'telemetry-section-head');
  const titleWrap = document.createElement('div');
  titleWrap.style.display = 'flex';
  titleWrap.style.alignItems = 'center';
  titleWrap.style.gap = '10px';
  titleWrap.style.flexWrap = 'wrap';
  titleWrap.appendChild(createTextElement('span', 'telemetry-section-title', `Delivery Manifest · ${detail.order_number || ''}`));
  titleWrap.appendChild(createTextElement('span', `status ${getDeliveryStatusClass(detail.delivery_status)}`, detail.delivery_status || '—'));
  const isDetailBreached = Boolean(tempData && tempData.breach);
  const detailBreachBadge = createTextElement(
    'span',
    `status disputed${isDetailBreached ? '' : ' hidden'}`,
    'COLD-CHAIN BREACH'
  );
  titleWrap.appendChild(detailBreachBadge);
  head.appendChild(titleWrap);

  const hasCoords = (
    detail.warehouse_gps_latitude !== null &&
    detail.warehouse_gps_latitude !== undefined &&
    detail.warehouse_gps_longitude !== null &&
    detail.warehouse_gps_longitude !== undefined &&
    !Number.isNaN(Number(detail.warehouse_gps_latitude)) &&
    !Number.isNaN(Number(detail.warehouse_gps_longitude))
  );
  const lat = hasCoords ? Number(detail.warehouse_gps_latitude) : null;
  const lng = hasCoords ? Number(detail.warehouse_gps_longitude) : null;
  const gpsLabel = hasCoords ? `Warehouse GPS: ${lat.toFixed(6)}, ${lng.toFixed(6)}` : 'Warehouse GPS: Not specified';
  head.appendChild(createTextElement('span', 'telemetry-gps-tag mono', gpsLabel));
  card.appendChild(head);

  const grid = createTextElement('div', 'forecast-details-grid');
  grid.style.marginTop = '12px';
  addDetailItem(grid, 'Transporter Identity', detail.transporter_name || currentUser?.username || '—');
  addDetailItem(grid, 'Order Status', detail.order_status || '—');
  addDetailItem(grid, 'Farmer', detail.farmer_name || '—');
  addDetailItem(grid, 'Buyer', detail.buyer_company_name || '—');
  addDetailItem(grid, 'Destination Warehouse', detail.destination_warehouse || '—');
  addDetailItem(grid, 'Assigned At', formatTimestamp(detail.assigned_at), 'mono');
  addDetailItem(grid, 'Picked Up At', formatTimestamp(detail.picked_up_at), 'mono');
  addDetailItem(grid, 'Delivered At', formatTimestamp(detail.delivered_at), 'mono');
  if (detail.delivery_note) {
    addDetailItem(grid, 'Delivery Note', detail.delivery_note);
  }
  card.appendChild(grid);

  // Task 3.2: Cold-Chain Temperature Summary & Readings List (GET /api/logistics/orders/<id>/temperature)
  if (tempData) {
    const tempSectionHead = createTextElement('div', 'telemetry-section-head');
    tempSectionHead.style.marginTop = '16px';
    tempSectionHead.appendChild(createTextElement('span', 'telemetry-section-title', 'Cold-Chain Temperature Summary'));
    const maxAllowedVal = tempData.max_temperature_celsius !== null && tempData.max_temperature_celsius !== undefined
      ? `${Number(tempData.max_temperature_celsius).toFixed(1)}°C`
      : '—';
    tempSectionHead.appendChild(createTextElement('span', 'telemetry-gps-tag mono', `Max Allowed: ${maxAllowedVal}`));
    card.appendChild(tempSectionHead);

    const tempGrid = createTextElement('div', 'forecast-details-grid');
    tempGrid.style.marginTop = '10px';
    addDetailItem(tempGrid, 'Readings Count', String(tempData.reading_count ?? 0), 'mono');
    addDetailItem(
      tempGrid,
      'Min Temp',
      tempData.min_c !== null && tempData.min_c !== undefined ? `${Number(tempData.min_c).toFixed(1)}°C` : '—',
      'mono'
    );
    addDetailItem(
      tempGrid,
      'Max Temp',
      tempData.max_c !== null && tempData.max_c !== undefined ? `${Number(tempData.max_c).toFixed(1)}°C` : '—',
      'mono'
    );
    addDetailItem(
      tempGrid,
      'Last Temp',
      tempData.last_c !== null && tempData.last_c !== undefined ? `${Number(tempData.last_c).toFixed(1)}°C` : '—',
      'mono'
    );
    addDetailItem(tempGrid, 'Last Recorded At', formatTimestamp(tempData.last_recorded_at), 'mono');
    addDetailItem(tempGrid, 'Breach Status', isDetailBreached ? 'BREACH RECORDED' : 'Within Limit');
    card.appendChild(tempGrid);

    const readings = Array.isArray(tempData.readings) ? tempData.readings : [];
    if (readings.length === 0) {
      const noReadingsEl = createTextElement('div', 'cell-batch', 'No cold-chain temperature readings logged yet.');
      noReadingsEl.style.marginTop = '10px';
      card.appendChild(noReadingsEl);
    } else {
      const readingsWrap = createTextElement('div', 'table-scroll');
      readingsWrap.style.marginTop = '10px';
      const rTable = createTextElement('table', 'crop-table');

      const rHead = document.createElement('thead');
      const rHeadRow = document.createElement('tr');
      ['Checkpoint', 'Temperature', 'Status', 'Recorded At'].forEach((hdr) => {
        const th = document.createElement('th');
        th.scope = 'col';
        th.textContent = hdr;
        rHeadRow.appendChild(th);
      });
      rHead.appendChild(rHeadRow);
      rTable.appendChild(rHead);

      const rBody = document.createElement('tbody');
      const limitNum = Number(tempData.max_temperature_celsius);
      readings.forEach((reading) => {
        const rTr = document.createElement('tr');
        rTr.appendChild(createTextElement('td', 'mono', reading.checkpoint || '—'));
        const tempVal = Number(reading.temperature_c);
        rTr.appendChild(createTextElement('td', 'mono', Number.isFinite(tempVal) ? `${tempVal.toFixed(1)}°C` : '—'));
        const rStatusTd = document.createElement('td');
        const rBreach = Number.isFinite(limitNum) && Number.isFinite(tempVal) && tempVal > limitNum;
        if (rBreach) {
          rStatusTd.appendChild(createTextElement('span', 'status disputed', 'Breach'));
        } else {
          rStatusTd.appendChild(createTextElement('span', 'status delivered', 'OK'));
        }
        rTr.appendChild(rStatusTd);
        rTr.appendChild(createTextElement('td', 'cell-date mono', formatTimestamp(reading.recorded_at)));
        rBody.appendChild(rTr);
      });
      rTable.appendChild(rBody);
      readingsWrap.appendChild(rTable);
      card.appendChild(readingsWrap);
    }
  }

  // Read-only Warehouse GPS Mini-Map (Leaflet pattern matching dashboard.js)
  if (hasCoords) {
    const mapBox = document.createElement('div');
    mapBox.style.height = '220px';
    mapBox.style.width = '100%';
    mapBox.style.marginTop = '12px';
    mapBox.style.borderRadius = '10px';
    mapBox.style.border = '1px solid var(--line)';
    mapBox.style.overflow = 'hidden';
    mapBox.setAttribute('aria-label', `Read-only map of ${detail.destination_warehouse || 'destination warehouse'}`);
    card.appendChild(mapBox);

    container.appendChild(card);

    if (window.L) {
      const satelliteLayer = L.tileLayer(
        'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
        { attribution: 'Tiles &copy; Esri', maxZoom: 18 }
      );
      const streetLayer = L.tileLayer(
        'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
        { attribution: '&copy; OpenStreetMap contributors', maxZoom: 19 }
      );

      activeDetailMapInstance = L.map(mapBox, {
        center: [lat, lng],
        zoom: 14,
        layers: [satelliteLayer]
      });
      L.control.layers({ Satellite: satelliteLayer, Street: streetLayer }).addTo(activeDetailMapInstance);

      const marker = L.marker([lat, lng], { draggable: false }).addTo(activeDetailMapInstance);
      marker.bindPopup(document.createTextNode(detail.destination_warehouse || 'Destination Warehouse')).openPopup();

      requestAnimationFrame(() => {
        if (activeDetailMapInstance) activeDetailMapInstance.invalidateSize();
      });
      setTimeout(() => {
        if (activeDetailMapInstance) activeDetailMapInstance.invalidateSize();
      }, 250);
    } else {
      mapBox.textContent = `Map preview unavailable offline. Coordinates: ${lat.toFixed(6)}, ${lng.toFixed(6)}`;
      mapBox.style.display = 'flex';
      mapBox.style.alignItems = 'center';
      mapBox.style.justifyContent = 'center';
      mapBox.style.fontSize = '13px';
      mapBox.style.color = 'var(--ink-soft)';
    }
  } else {
    container.appendChild(card);
  }
}

// =========================================================================
// 8. ORCHESTRATION & EVENT WIRING
// =========================================================================
async function refreshAllData() {
  await Promise.all([
    fetchDashboardSummary(),
    fetchOpenJobs(openJobsPage),
    fetchAssignedDeliveries(deliveriesPage)
  ]);
}

document.addEventListener('DOMContentLoaded', () => {
  initProfileHeader();
  refreshAllData();

  if (refreshConsoleBtn) {
    refreshConsoleBtn.addEventListener('click', () => refreshAllData());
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

  // Open Jobs Pagination
  if (openJobsPrevBtn) {
    openJobsPrevBtn.addEventListener('click', () => {
      if (openJobsPage > 1) fetchOpenJobs(openJobsPage - 1);
    });
  }
  if (openJobsNextBtn) {
    openJobsNextBtn.addEventListener('click', () => {
      if (openJobsPage < openJobsTotalPages) fetchOpenJobs(openJobsPage + 1);
    });
  }

  // Deliveries Status Chips
  deliveryChips.forEach((chip) => {
    if (chip) {
      chip.addEventListener('click', () => {
        deliveryChips.forEach((c) => c && c.classList.remove('active'));
        chip.classList.add('active');
        currentDeliveryStatus = chip.getAttribute('data-status') || '';
        fetchAssignedDeliveries(1);
      });
    }
  });

  // Deliveries Pagination
  if (deliveriesPrevBtn) {
    deliveriesPrevBtn.addEventListener('click', () => {
      if (deliveriesPage > 1) fetchAssignedDeliveries(deliveriesPage - 1);
    });
  }
  if (deliveriesNextBtn) {
    deliveriesNextBtn.addEventListener('click', () => {
      if (deliveriesPage < deliveriesTotalPages) fetchAssignedDeliveries(deliveriesPage + 1);
    });
  }

  // Modal Controls
  if (closeOrderActionModalBtn) {
    closeOrderActionModalBtn.addEventListener('click', closeOrderActionModal);
  }
  if (cancelOrderActionBtn) {
    cancelOrderActionBtn.addEventListener('click', closeOrderActionModal);
  }
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.addEventListener('click', submitOrderActionModal);
  }
  if (orderActionModal) {
    orderActionModal.addEventListener('click', (e) => {
      if (e.target === orderActionModal) closeOrderActionModal();
    });
  }
  if (deliveryNoteInput) {
    deliveryNoteInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        submitOrderActionModal();
      }
    });
  }
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && orderActionModal && !orderActionModal.classList.contains('hidden')) {
      closeOrderActionModal();
    }
  });
});
