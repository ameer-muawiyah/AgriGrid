/**
 * AgriGrid — Platform Admin Users Controller (Increment 5 — Phase 2, Part A)
 * Manages GET /api/admin/users listing, POST /api/admin/users officer provisioning,
 * POST /api/admin/users/<id>/suspend, and POST /api/admin/users/<id>/reinstate.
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
const refreshUsersBtn = document.getElementById('refreshUsersBtn');
const toastContainer = document.getElementById('toastContainer');
const usersAlertBox = document.getElementById('usersAlertBox');

const provisionOfficerForm = document.getElementById('provisionOfficerForm');
const provisionAlertBox = document.getElementById('provisionAlertBox');
const provUsername = document.getElementById('provUsername');
const provPassword = document.getElementById('provPassword');
const provEmail = document.getElementById('provEmail');
const provisionSubmitBtn = document.getElementById('provisionSubmitBtn');

const usersTable = document.getElementById('usersTable');
const usersTableBody = document.getElementById('usersTableBody');
const usersEmpty = document.getElementById('usersEmpty');
const usersLoading = document.getElementById('usersLoading');
const usersCountBadge = document.getElementById('usersCountBadge');

// =========================================================================
// 3. HELPERS (Humanised Labels, Formatting, Safe DOM Construction)
// =========================================================================
function createTextElement(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined && text !== null) el.textContent = String(text);
  return el;
}

function formatRoleLabel(rawRole) {
  const map = {
    farmer: 'Farmer',
    buyer: 'Buyer',
    transporter: 'Transporter',
    agronomist: 'Agronomist',
    compliance_officer: 'Platform Admin'
  };
  const key = String(rawRole || '').toLowerCase();
  return map[key] || String(rawRole || 'Unknown');
}

function formatTimestamp(isoStr) {
  if (!isoStr) return '—';
  const raw = String(isoStr);
  if (raw.length >= 16) {
    return `${raw.replace('T', ' ').substring(0, 16)} UTC`;
  }
  return raw;
}

function showPageAlert(message) {
  if (!usersAlertBox) return;
  usersAlertBox.textContent = message;
  usersAlertBox.classList.remove('hidden');
}

function clearPageAlert() {
  if (!usersAlertBox) return;
  usersAlertBox.textContent = '';
  usersAlertBox.classList.add('hidden');
}

function showProvisionAlert(message) {
  if (!provisionAlertBox) return;
  provisionAlertBox.textContent = message;
  provisionAlertBox.classList.remove('hidden');
}

function clearProvisionAlert() {
  if (!provisionAlertBox) return;
  provisionAlertBox.textContent = '';
  provisionAlertBox.classList.add('hidden');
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
  if (usersLoading) usersLoading.classList.toggle('hidden', !isLoading);
  if (isLoading) {
    if (usersTable) usersTable.classList.add('hidden');
    if (usersEmpty) usersEmpty.classList.add('hidden');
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
    if (usersTable) usersTable.classList.add('hidden');
    if (usersEmpty) usersEmpty.classList.add('hidden');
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
  if (headerUsername) headerUsername.textContent = 'User Governance';
  if (userAvatar) userAvatar.textContent = uname.charAt(0).toUpperCase();
}

// =========================================================================
// 5. USERS LISTING, SUSPEND, REINSTATE
// =========================================================================
async function fetchUsers() {
  clearPageAlert();
  setLoading(true);

  try {
    const resp = await fetch(`${API_BASE_URL}/admin/users`, {
      method: 'GET',
      headers: getAuthHeaders()
    });
    const resData = await resp.json().catch(() => null);
    setLoading(false);

    if (handleAuthOrRoleError(resp.status, resData)) return;

    if (!resp.ok || !resData || !resData.success) {
      const errMsg = (resData && resData.error) ? resData.error : 'Unable to load platform accounts.';
      showPageAlert(errMsg);
      showToast(errMsg, 'error');
      renderUsers([]);
      return;
    }

    const items = Array.isArray(resData.data) ? resData.data : [];
    renderUsers(items);
  } catch (err) {
    console.error('Failed to fetch users:', err);
    setLoading(false);
    const netMsg = `Network error reaching AgriGrid Gateway at ${API_BASE_URL}.`;
    showPageAlert(netMsg);
    showToast(netMsg, 'error');
    renderUsers([]);
  }
}

function renderUsers(items) {
  if (!usersTableBody) return;
  usersTableBody.innerHTML = '';

  const count = items.length;
  if (usersCountBadge) {
    usersCountBadge.textContent = `${count} ${count === 1 ? 'Account' : 'Accounts'}`;
  }

  if (count === 0) {
    if (usersTable) usersTable.classList.add('hidden');
    if (usersEmpty) usersEmpty.classList.remove('hidden');
    return;
  }

  if (usersEmpty) usersEmpty.classList.add('hidden');
  if (usersTable) usersTable.classList.remove('hidden');

  const signedInUserId = currentUser && currentUser.user_id !== undefined ? Number(currentUser.user_id) : null;

  items.forEach((user) => {
    const tr = document.createElement('tr');
    const isSelf = signedInUserId !== null && Number(user.id) === signedInUserId;
    const isOfficer = String(user.role || '').toLowerCase() === 'compliance_officer';
    const isActive = Number(user.is_active) === 1;

    // 1. Username
    const userTd = document.createElement('td');
    const unameEl = createTextElement('div', 'crop-name mono', user.username || `#${user.id}`);
    userTd.appendChild(unameEl);
    if (user.email || isSelf) {
      const metaParts = [];
      if (isSelf) metaParts.push('Signed in');
      if (user.email) metaParts.push(user.email);
      userTd.appendChild(createTextElement('div', 'cell-date', metaParts.join(' · ')));
    }
    tr.appendChild(userTd);

    // 2. Role (Humanised)
    const roleTd = document.createElement('td');
    roleTd.textContent = formatRoleLabel(user.role);
    tr.appendChild(roleTd);

    // 3. Status (Active / Suspended)
    const statusTd = document.createElement('td');
    const statusPill = createTextElement(
      'span',
      `status ${isActive ? 'delivered' : 'disputed'}`,
      isActive ? 'Active' : 'Suspended'
    );
    statusTd.appendChild(statusPill);
    tr.appendChild(statusTd);

    // 4. Suspension Details (reason and date for suspended accounts)
    const suspTd = document.createElement('td');
    if (!isActive) {
      const reasonText = user.suspended_reason || 'No reason recorded';
      const reasonLine = createTextElement('div', 'cell-date', reasonText);
      reasonLine.style.color = 'var(--ink)';
      reasonLine.style.fontWeight = '500';
      suspTd.appendChild(reasonLine);
      if (user.suspended_at) {
        const dateLine = createTextElement('div', 'cell-date', `Suspended ${formatTimestamp(user.suspended_at)}`);
        dateLine.style.fontSize = '11px';
        dateLine.style.marginTop = '2px';
        suspTd.appendChild(dateLine);
      }
    } else {
      suspTd.className = 'cell-price-na';
      suspTd.textContent = '—';
    }
    tr.appendChild(suspTd);

    // 5. Actions
    const actionTd = document.createElement('td');
    actionTd.className = 'cell-actions';

    if (isOfficer || isSelf) {
      const protectedEl = createTextElement('span', 'cell-date', isSelf ? 'Current operator' : 'Protected operator');
      actionTd.appendChild(protectedEl);
    } else if (isActive) {
      const suspendForm = document.createElement('form');
      suspendForm.setAttribute('novalidate', 'novalidate');
      suspendForm.style.display = 'inline-flex';
      suspendForm.style.alignItems = 'center';
      suspendForm.style.justifyContent = 'flex-end';
      suspendForm.style.gap = '6px';
      suspendForm.style.flexWrap = 'wrap';

      const reasonInput = document.createElement('input');
      reasonInput.type = 'text';
      reasonInput.required = true;
      reasonInput.maxLength = 300;
      reasonInput.placeholder = 'Suspension reason (required)';
      reasonInput.setAttribute('aria-label', `Suspension reason for ${user.username}`);
      reasonInput.style.width = '185px';
      reasonInput.style.minHeight = '32px';
      reasonInput.style.padding = '4px 10px';
      reasonInput.style.borderRadius = '8px';
      reasonInput.style.border = '1.5px solid var(--line)';
      reasonInput.style.background = 'var(--paper)';
      reasonInput.style.color = 'var(--ink)';
      reasonInput.style.fontSize = '12px';

      const suspendBtn = createTextElement('button', 'btn-order-action cancel', 'Suspend');
      suspendBtn.type = 'submit';

      const inlineErr = createTextElement('div', 'cell-date hidden', '');
      inlineErr.style.color = 'var(--danger)';
      inlineErr.style.fontWeight = '600';
      inlineErr.style.fontSize = '11.5px';
      inlineErr.style.width = '100%';
      inlineErr.style.textAlign = 'right';

      suspendForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        clearPageAlert();
        inlineErr.textContent = '';
        inlineErr.classList.add('hidden');

        suspendBtn.disabled = true;
        suspendBtn.textContent = 'Suspending…';
        try {
          const resp = await fetch(`${API_BASE_URL}/admin/users/${user.id}/suspend`, {
            method: 'POST',
            headers: getAuthHeaders(),
            body: JSON.stringify({ reason: reasonInput.value })
          });
          const resData = await resp.json().catch(() => null);

          if (handleAuthOrRoleError(resp.status, resData)) return;

          if (resp.ok && resData && resData.success) {
            showToast(`Account ${user.username} suspended.`, 'success');
            await fetchUsers();
          } else {
            const exactErr = (resData && resData.error) ? resData.error : 'Unable to suspend user.';
            inlineErr.textContent = exactErr;
            inlineErr.classList.remove('hidden');
            showPageAlert(exactErr);
            showToast(exactErr, 'error');
          }
        } catch (err) {
          console.error('Suspend user error:', err);
          const netErr = 'Network error while suspending account.';
          inlineErr.textContent = netErr;
          inlineErr.classList.remove('hidden');
          showToast(netErr, 'error');
        } finally {
          suspendBtn.disabled = false;
          suspendBtn.textContent = 'Suspend';
        }
      });

      suspendForm.appendChild(reasonInput);
      suspendForm.appendChild(suspendBtn);
      suspendForm.appendChild(inlineErr);
      actionTd.appendChild(suspendForm);
    } else {
      const reinstateBtn = createTextElement('button', 'btn-order-action confirm', 'Reinstate');
      reinstateBtn.type = 'button';
      reinstateBtn.addEventListener('click', async () => {
        clearPageAlert();
        reinstateBtn.disabled = true;
        reinstateBtn.textContent = 'Reinstating…';
        try {
          const resp = await fetch(`${API_BASE_URL}/admin/users/${user.id}/reinstate`, {
            method: 'POST',
            headers: getAuthHeaders(),
            body: JSON.stringify({})
          });
          const resData = await resp.json().catch(() => null);

          if (handleAuthOrRoleError(resp.status, resData)) return;

          if (resp.ok && resData && resData.success) {
            showToast(`Account ${user.username} reinstated.`, 'success');
            await fetchUsers();
          } else {
            const exactErr = (resData && resData.error) ? resData.error : 'Unable to reinstate user.';
            showPageAlert(exactErr);
            showToast(exactErr, 'error');
          }
        } catch (err) {
          console.error('Reinstate user error:', err);
          showToast('Network error while reinstating account.', 'error');
        } finally {
          reinstateBtn.disabled = false;
          reinstateBtn.textContent = 'Reinstate';
        }
      });
      actionTd.appendChild(reinstateBtn);
    }

    tr.appendChild(actionTd);
    usersTableBody.appendChild(tr);
  });
}

// =========================================================================
// 6. OFFICER PROVISIONING FORM
// =========================================================================
if (provisionOfficerForm) {
  provisionOfficerForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    clearProvisionAlert();
    clearPageAlert();

    const usernameVal = provUsername ? provUsername.value : '';
    const passwordVal = provPassword ? provPassword.value : '';
    const emailVal = provEmail ? provEmail.value.trim() : '';

    if (provisionSubmitBtn) {
      provisionSubmitBtn.disabled = true;
      provisionSubmitBtn.textContent = 'Provisioning…';
    }

    try {
      const resp = await fetch(`${API_BASE_URL}/admin/users`, {
        method: 'POST',
        headers: getAuthHeaders(),
        body: JSON.stringify({
          username: usernameVal,
          password: passwordVal,
          email: emailVal || null,
          role: 'compliance_officer'
        })
      });
      const resData = await resp.json().catch(() => null);

      if (handleAuthOrRoleError(resp.status, resData)) return;

      if (resp.ok && resData && resData.success) {
        const createdName = (resData.data && resData.data.username) || usernameVal.trim();
        provisionOfficerForm.reset();
        showToast(`Platform Admin account "${createdName}" provisioned.`, 'success');
        await fetchUsers();
      } else {
        const exactErr = (resData && resData.error) ? resData.error : 'Unable to provision operator account.';
        showProvisionAlert(exactErr);
        showToast(exactErr, 'error');
      }
    } catch (err) {
      console.error('Provision officer error:', err);
      const netErr = 'Network error while provisioning operator account.';
      showProvisionAlert(netErr);
      showToast(netErr, 'error');
    } finally {
      if (provisionSubmitBtn) {
        provisionSubmitBtn.disabled = false;
        provisionSubmitBtn.textContent = 'Create Platform Admin';
      }
    }
  });
}

// =========================================================================
// 7. ORCHESTRATION & EVENTS
// =========================================================================
document.addEventListener('DOMContentLoaded', () => {
  initProfileHeader();
  fetchUsers();

  if (refreshUsersBtn) {
    refreshUsersBtn.addEventListener('click', () => fetchUsers());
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
