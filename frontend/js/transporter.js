/**
 * AgriGrid — Transporter Job Board Controller (Increment 3 — Page Split, Task S1)
 * Handles Open Jobs dispatch board, verification status banner, summary metrics,
 * and atomic job claiming. Deliveries, detail, and cold-chain logging live in
 * transporter_deliveries.js.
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
const transporterWalletBalance = document.getElementById('transporterWalletBalance');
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

// Reusable Confirmation Modal
const orderActionModal = document.getElementById('orderActionModal');
const orderActionModalTitle = document.getElementById('orderActionModalTitle');
const orderActionModalAlert = document.getElementById('orderActionModalAlert');
const orderActionModalMessage = document.getElementById('orderActionModalMessage');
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

let pendingActionHandler = null;
let isActionSubmitting = false;

// =========================================================================
// 4. UTILITIES & SHARED TOAST / MODAL HELPERS
// =========================================================================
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

function formatFeeRs(val) {
  const num = parseFloat(val);
  if (!Number.isFinite(num)) return 'No fee posted';
  const hasFraction = Math.abs(num - Math.round(num)) >= 0.005;
  return `Rs ${num.toLocaleString('en-US', {
    minimumFractionDigits: hasFraction ? 2 : 0,
    maximumFractionDigits: hasFraction ? 2 : 0
  })}`;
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
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.disabled = false;
    confirmOrderActionBtn.textContent = 'Confirm';
    confirmOrderActionBtn.className = 'btn small';
  }
  pendingActionHandler = null;
  isActionSubmitting = false;
}

function openOrderActionModal({ title, message, confirmLabel = 'Confirm', confirmClass = 'btn small', onAction }) {
  if (!orderActionModal) return;
  pendingActionHandler = onAction;
  isActionSubmitting = false;

  if (orderActionModalTitle) orderActionModalTitle.textContent = title;
  if (orderActionModalMessage) orderActionModalMessage.textContent = message;
  if (orderActionModalAlert) {
    orderActionModalAlert.classList.add('hidden');
    orderActionModalAlert.textContent = '';
  }
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.disabled = false;
    confirmOrderActionBtn.textContent = confirmLabel;
    confirmOrderActionBtn.className = confirmClass;
  }

  orderActionModal.classList.remove('hidden');
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.focus();
  }
}

async function submitOrderActionModal() {
  if (isActionSubmitting || typeof pendingActionHandler !== 'function') return;

  const handler = pendingActionHandler;
  isActionSubmitting = true;
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.disabled = true;
    confirmOrderActionBtn.textContent = 'Processing...';
  }

  try {
    await handler();
  } finally {
    closeOrderActionModal();
  }
}

// =========================================================================
// 5. IDENTITY, VERIFICATION BANNER & SUMMARY COUNTS
// =========================================================================
function initProfileHeader() {
  if (!currentUser) return;
  const username = currentUser.username || 'Transporter';
  if (headerTransporterName) headerTransporterName.textContent = username;
  if (headerRoleBadge) headerRoleBadge.textContent = 'Transporter';
  if (headerUsername) headerUsername.textContent = currentUser.email || 'Logistics Fleet';
  if (userAvatar) userAvatar.textContent = username.charAt(0).toUpperCase();
}

async function fetchTransporterWallet() {
  if (!transporterWalletBalance) return;
  try {
    const resp = await fetch(`${API_BASE_URL}/transporter/wallet`, {
      method: 'GET',
      headers: getAuthHeaders()
    });
    if (handleAuthFailure(resp.status)) return;
    if (!resp.ok) {
      transporterWalletBalance.textContent = 'Rs —';
      return;
    }
    const resData = await resp.json().catch(() => null);
    if (resData && resData.success && resData.data && typeof resData.data.balance_pkr === 'number') {
      const formatted = Number(resData.data.balance_pkr).toLocaleString('en-US', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
      });
      transporterWalletBalance.textContent = `Rs ${formatted}`;
    } else {
      transporterWalletBalance.textContent = 'Rs —';
    }
  } catch (err) {
    transporterWalletBalance.textContent = 'Rs —';
  }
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

    if (job.delivery_fee_pkr !== null && job.delivery_fee_pkr !== undefined) {
      const feeCell = createTextElement('td', 'cell-price', formatFeeRs(job.delivery_fee_pkr));
      feeCell.style.fontWeight = '700';
      tr.appendChild(feeCell);
    } else {
      tr.appendChild(createTextElement('td', 'cell-price-na', 'No fee posted'));
    }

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
    if (openJobsTotal === 0) {
      openJobsPaginationInfo.textContent = 'No jobs to show';
    } else {
      const start = (openJobsPage - 1) * openJobsLimit + 1;
      const end = Math.min(openJobsPage * openJobsLimit, openJobsTotal);
      openJobsPaginationInfo.textContent = `Showing ${start} to ${end} of ${openJobsTotal} jobs`;
    }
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
// 7. ORCHESTRATION & EVENT WIRING
// =========================================================================
async function refreshAllData() {
  await Promise.all([
    fetchTransporterWallet(),
    fetchDashboardSummary(),
    fetchOpenJobs(openJobsPage)
  ]);
}

document.addEventListener('DOMContentLoaded', () => {
  initProfileHeader();
  if (openJobsPaginationInfo) openJobsPaginationInfo.textContent = 'No jobs to show';
  const emptyCopy = openJobsEmpty ? openJobsEmpty.querySelector('p') : null;
  if (emptyCopy) {
    emptyCopy.textContent = 'Unclaimed Escrow Funded orders will appear here as buyers complete checkout.';
  }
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
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && orderActionModal && !orderActionModal.classList.contains('hidden')) {
      closeOrderActionModal();
    }
  });
});
