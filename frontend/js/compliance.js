/**
 * AgriGrid — Compliance Console Controller (Increment 3 — Phase 5, Task 5.10)
 * Manages Compliance Officer review of submitted transporter registrations:
 * queue summary counts, list filtering, Approve, and modal-backed Reject with reason.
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
const refreshComplianceBtn = document.getElementById('refreshComplianceBtn');
const toastContainer = document.getElementById('toastContainer');

// Metric Cards
const statPending = document.getElementById('statPending');
const statVerified = document.getElementById('statVerified');
const statRejected = document.getElementById('statRejected');

// Verifications Queue
const verificationsTableBody = document.getElementById('verificationsTableBody');
const verificationsEmpty = document.getElementById('verificationsEmpty');
const verificationsLoading = document.getElementById('verificationsLoading');
const verificationsCountBadge = document.getElementById('verificationsCountBadge');

const verifyChipAll = document.getElementById('verifyChipAll');
const verifyChipPending = document.getElementById('verifyChipPending');
const verifyChipVerified = document.getElementById('verifyChipVerified');
const verifyChipRejected = document.getElementById('verifyChipRejected');

const verifyChips = [
  verifyChipAll,
  verifyChipPending,
  verifyChipVerified,
  verifyChipRejected
];

// Reusable Rejection Reason Modal
const orderActionModal = document.getElementById('orderActionModal');
const orderActionModalTitle = document.getElementById('orderActionModalTitle');
const orderActionModalAlert = document.getElementById('orderActionModalAlert');
const orderActionModalMessage = document.getElementById('orderActionModalMessage');
const rejectionReasonWrap = document.getElementById('rejectionReasonWrap');
const rejectionReasonInput = document.getElementById('rejectionReasonInput');
const closeOrderActionModalBtn = document.getElementById('closeOrderActionModalBtn');
const cancelOrderActionBtn = document.getElementById('cancelOrderActionBtn');
const confirmOrderActionBtn = document.getElementById('confirmOrderActionBtn');

// =========================================================================
// 3. STATE
// =========================================================================
let currentStatusFilter = '';
let pendingRejectTransporter = null;
let isModalSubmitting = false;

// =========================================================================
// 4. HELPERS (textContent-only DOM construction)
// =========================================================================
function createTextElement(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined && text !== null) el.textContent = String(text);
  return el;
}

function formatTimestamp(isoStr) {
  if (!isoStr) return '—';
  const raw = String(isoStr);
  if (raw.length >= 16) {
    return `${raw.replace('T', ' ').substring(0, 16)} UTC`;
  }
  return raw;
}

function getVerificationBadgeClass(status) {
  if (status === 'pending') return 'escrow-funded';
  if (status === 'verified') return 'delivered';
  if (status === 'rejected') return 'disputed';
  return 'cancelled';
}

function formatVerificationStatusLabel(status) {
  const map = {
    pending: 'Pending',
    verified: 'Verified',
    rejected: 'Rejected'
  };
  return map[String(status || '').toLowerCase()] || String(status || '');
}

function showToast(message, type = 'info') {
  if (!toastContainer) return;

  const toast = document.createElement('div');
  toast.className = type === 'error' ? 'toast-banner toast-error' : 'toast-banner toast-success';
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

function initProfileHeader() {
  if (!currentUser) return;
  const username = currentUser.username || 'Compliance Officer';
  if (headerOfficerName) headerOfficerName.textContent = username;
  if (headerRoleBadge) headerRoleBadge.textContent = 'Compliance Officer';
  if (headerUsername) headerUsername.textContent = currentUser.email || 'Verification Queue';
  if (userAvatar) userAvatar.textContent = username.charAt(0).toUpperCase();
}

// =========================================================================
// 5. SUMMARY & QUEUE DATA
// =========================================================================
function setSummaryCounts(pendingCnt, verifiedCnt, rejectedCnt) {
  if (statPending) statPending.textContent = String(pendingCnt ?? 0);
  if (statVerified) statVerified.textContent = String(verifiedCnt ?? 0);
  if (statRejected) statRejected.textContent = String(rejectedCnt ?? 0);
}

async function fetchComplianceSummary() {
  try {
    const resp = await fetch(`${BASE_ORIGIN}/dashboard/compliance`, {
      method: 'GET',
      headers: getAuthHeaders()
    });
    if (handleAuthFailure(resp.status)) return false;

    const resData = await resp.json().catch(() => null);
    if (resp.ok && resData && resData.success && resData.data) {
      const s = resData.data;
      setSummaryCounts(s.pending_count, s.verified_count, s.rejected_count);
      return true;
    }
  } catch (err) {
    console.warn('Unable to reach /dashboard/compliance summary:', err);
  }
  return false;
}

async function fetchVerifications(summaryLoadedFromDashboard = false) {
  if (!verificationsTableBody) return;
  if (verificationsLoading) verificationsLoading.classList.remove('hidden');
  if (verificationsEmpty) verificationsEmpty.classList.add('hidden');

  try {
    let url = `${API_BASE_URL}/compliance/verifications`;
    if (currentStatusFilter) {
      url += `?status=${encodeURIComponent(currentStatusFilter)}`;
    }

    const resp = await fetch(url, {
      method: 'GET',
      headers: getAuthHeaders()
    });
    if (handleAuthFailure(resp.status)) return;

    const resData = await resp.json().catch(() => null);
    if (resp.ok && resData && resData.success) {
      const profiles = Array.isArray(resData.data) ? resData.data : [];
      renderVerificationsTable(profiles);

      // Keep counts synced cleanly even if /dashboard/compliance is unavailable
      if (!summaryLoadedFromDashboard && !currentStatusFilter) {
        const counts = { pending: 0, verified: 0, rejected: 0 };
        profiles.forEach((p) => {
          if (Object.prototype.hasOwnProperty.call(counts, p.verification_status)) {
            counts[p.verification_status] += 1;
          }
        });
        setSummaryCounts(counts.pending, counts.verified, counts.rejected);
      }
    } else {
      showToast(resData?.error || 'Failed to retrieve transporter verifications.', 'error');
      renderVerificationsTable([]);
    }
  } catch (err) {
    console.error('Fetch verifications error:', err);
    showToast(`Network error reaching ${API_BASE_URL}. Ensure backend is active.`, 'error');
    renderVerificationsTable([]);
  } finally {
    if (verificationsLoading) verificationsLoading.classList.add('hidden');
  }
}

function renderVerificationsTable(profiles) {
  if (!verificationsTableBody) return;
  verificationsTableBody.textContent = '';

  const totalCount = profiles ? profiles.length : 0;
  if (verificationsCountBadge) {
    verificationsCountBadge.textContent = `${totalCount} ${totalCount === 1 ? 'Profile' : 'Profiles'}`;
  }

  if (!profiles || profiles.length === 0) {
    if (verificationsEmpty) verificationsEmpty.classList.remove('hidden');
    return;
  }
  if (verificationsEmpty) verificationsEmpty.classList.add('hidden');

  profiles.forEach((profile) => {
    const tr = document.createElement('tr');
    const vStatus = profile.verification_status || 'pending';

    tr.appendChild(createTextElement('td', 'cell-id mono', profile.username || '—'));
    tr.appendChild(createTextElement('td', 'crop-name', profile.full_name || '—'));
    tr.appendChild(createTextElement('td', 'mono cell-date', profile.phone || '—'));
    tr.appendChild(createTextElement('td', 'mono cell-date', profile.cnic || '—'));

    const vehicleTd = document.createElement('td');
    vehicleTd.appendChild(createTextElement('div', 'crop-name', profile.vehicle_type || '—'));
    vehicleTd.appendChild(createTextElement('div', 'cell-batch mono', profile.vehicle_plate || '—'));
    tr.appendChild(vehicleTd);

    const statusTd = document.createElement('td');
    statusTd.appendChild(createTextElement('span', `status ${getVerificationBadgeClass(vStatus)}`, formatVerificationStatusLabel(vStatus)));
    if (vStatus === 'rejected' && profile.rejection_reason) {
      statusTd.appendChild(createTextElement('div', 'cell-batch', `Reason: ${profile.rejection_reason}`));
    }
    tr.appendChild(statusTd);

    tr.appendChild(createTextElement('td', 'cell-date mono', formatTimestamp(profile.created_at)));

    const actionTd = createTextElement('td', 'cell-actions');
    if (vStatus === 'pending') {
      const actionGroup = createTextElement('div', 'action-group');

      const approveBtn = createTextElement('button', 'btn-order-action confirm', 'Approve');
      approveBtn.type = 'button';
      approveBtn.addEventListener('click', () => handleApproveTransporter(profile, approveBtn));
      actionGroup.appendChild(approveBtn);

      const rejectBtn = createTextElement('button', 'btn-order-action cancel', 'Reject');
      rejectBtn.type = 'button';
      rejectBtn.addEventListener('click', () => openRejectModal(profile));
      actionGroup.appendChild(rejectBtn);

      actionTd.appendChild(actionGroup);
    }
    tr.appendChild(actionTd);

    verificationsTableBody.appendChild(tr);
  });
}

// =========================================================================
// 6. APPROVE & REJECT ACTIONS
// =========================================================================
async function handleApproveTransporter(profile, approveBtn) {
  const tid = profile.transporter_id;
  if (approveBtn) {
    approveBtn.disabled = true;
    approveBtn.textContent = 'Approving...';
  }

  try {
    const resp = await fetch(`${API_BASE_URL}/compliance/verifications/${tid}/approve`, {
      method: 'POST',
      headers: getAuthHeaders()
    });
    if (handleAuthFailure(resp.status)) return;

    const resData = await resp.json().catch(() => null);
    if (resp.ok && resData && resData.success) {
      showToast(`Transporter ${profile.username || `#${tid}`} verified successfully.`, 'success');
    } else {
      showToast(resData?.error || 'Unable to approve transporter.', 'error');
    }
  } catch (err) {
    console.error('Approve transporter error:', err);
    showToast('Network error while approving transporter.', 'error');
  } finally {
    await refreshAll();
  }
}

function closeRejectModal() {
  if (!orderActionModal) return;
  orderActionModal.classList.add('hidden');
  if (orderActionModalAlert) {
    orderActionModalAlert.textContent = '';
    orderActionModalAlert.classList.add('hidden');
  }
  if (rejectionReasonInput) rejectionReasonInput.value = '';
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.disabled = false;
    confirmOrderActionBtn.textContent = 'Reject Application';
  }
  pendingRejectTransporter = null;
  isModalSubmitting = false;
}

function openRejectModal(profile) {
  if (!orderActionModal) return;
  pendingRejectTransporter = profile;
  isModalSubmitting = false;

  if (orderActionModalTitle) {
    orderActionModalTitle.textContent = `Reject Transporter · ${profile.username || ''}`;
  }
  if (orderActionModalMessage) {
    const fullName = profile.full_name ? ` (${profile.full_name})` : '';
    orderActionModalMessage.textContent = `Provide a rejection reason for ${profile.username || 'this transporter'}${fullName}. They will see this reason on their console.`;
  }
  if (orderActionModalAlert) {
    orderActionModalAlert.textContent = '';
    orderActionModalAlert.classList.add('hidden');
  }
  if (rejectionReasonWrap) rejectionReasonWrap.classList.remove('hidden');
  if (rejectionReasonInput) rejectionReasonInput.value = '';
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.disabled = false;
    confirmOrderActionBtn.textContent = 'Reject Application';
  }

  orderActionModal.classList.remove('hidden');
  if (rejectionReasonInput) rejectionReasonInput.focus();
}

async function submitRejectModal() {
  if (isModalSubmitting || !pendingRejectTransporter) return;

  const reason = rejectionReasonInput ? rejectionReasonInput.value.trim() : '';
  if (!reason) {
    if (orderActionModalAlert) {
      orderActionModalAlert.textContent = 'A rejection reason is required.';
      orderActionModalAlert.classList.remove('hidden');
    }
    if (rejectionReasonInput) rejectionReasonInput.focus();
    return;
  }

  const profile = pendingRejectTransporter;
  const tid = profile.transporter_id;
  isModalSubmitting = true;
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.disabled = true;
    confirmOrderActionBtn.textContent = 'Submitting...';
  }

  try {
    const resp = await fetch(`${API_BASE_URL}/compliance/verifications/${tid}/reject`, {
      method: 'POST',
      headers: getAuthHeaders(),
      body: JSON.stringify({ reason })
    });
    if (handleAuthFailure(resp.status)) return;

    const resData = await resp.json().catch(() => null);
    if (resp.ok && resData && resData.success) {
      showToast(`Transporter ${profile.username || `#${tid}`} rejected.`, 'success');
      closeRejectModal();
      await refreshAll();
    } else {
      const errMsg = resData?.error || 'Unable to reject transporter.';
      showToast(errMsg, 'error');
      closeRejectModal();
      await refreshAll();
    }
  } catch (err) {
    console.error('Reject transporter error:', err);
    showToast('Network error while rejecting transporter.', 'error');
    closeRejectModal();
  }
}

// =========================================================================
// 7. ORCHESTRATION & EVENTS
// =========================================================================
async function refreshAll() {
  const summaryOk = await fetchComplianceSummary();
  await fetchVerifications(summaryOk);
}

document.addEventListener('DOMContentLoaded', () => {
  initProfileHeader();
  refreshAll();

  if (refreshComplianceBtn) {
    refreshComplianceBtn.addEventListener('click', () => refreshAll());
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

  verifyChips.forEach((chip) => {
    if (chip) {
      chip.addEventListener('click', () => {
        verifyChips.forEach((c) => c && c.classList.remove('active'));
        chip.classList.add('active');
        currentStatusFilter = chip.getAttribute('data-status') || '';
        refreshAll();
      });
    }
  });

  if (closeOrderActionModalBtn) {
    closeOrderActionModalBtn.addEventListener('click', closeRejectModal);
  }
  if (cancelOrderActionBtn) {
    cancelOrderActionBtn.addEventListener('click', closeRejectModal);
  }
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.addEventListener('click', submitRejectModal);
  }
  if (rejectionReasonInput) {
    rejectionReasonInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        submitRejectModal();
      }
    });
  }
  if (orderActionModal) {
    orderActionModal.addEventListener('click', (e) => {
      if (e.target === orderActionModal) closeRejectModal();
    });
  }
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && orderActionModal && !orderActionModal.classList.contains('hidden')) {
      closeRejectModal();
    }
  });
});
