/**
 * AgriGrid — Farmer Inbound Orders & Settlement Management
 * Handles inbound order tracking, cancellation/dispute actions, and wallet updates.
 */

const API_BASE_URL = 'http://127.0.0.1:5000/api';

// Auth Guard: Validate session exists and belongs to a farmer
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

if (currentUser && currentUser.role === 'buyer') {
  window.location.replace('buyer_dashboard.html');
} else if (currentUser && currentUser.role !== 'farmer') {
  window.location.replace('index.html');
}

function getAuthHeaders() {
  return {
    'Content-Type': 'application/json',
    'Authorization': `Bearer ${sessionStorage.getItem('agrigrid_token')}`
  };
}

// DOM Elements: Navigation & Identity
const navFarmerConsole = document.getElementById('navFarmerConsole');
const navFarmerOrders = document.getElementById('navFarmerOrders');
const navMarketplaceLink = document.getElementById('navMarketplaceLink');
const farmerWalletPill = document.getElementById('farmerWalletPill');
const farmerWalletBalance = document.getElementById('farmerWalletBalance');
const headerFarmNameDisplay = document.getElementById('headerFarmNameDisplay');
const headerFarmLocation = document.getElementById('headerFarmLocation');
const headerUsername = document.getElementById('headerUsername');
const userAvatar = document.getElementById('userAvatar');
const logoutBtn = document.getElementById('logoutBtn');
const toastContainer = document.getElementById('toastContainer');

// DOM Elements: Reusable Order Action Confirmation / Dispute Modal
const orderActionModal = document.getElementById('orderActionModal');
const orderActionModalTitle = document.getElementById('orderActionModalTitle');
const orderActionModalAlert = document.getElementById('orderActionModalAlert');
const orderActionModalMessage = document.getElementById('orderActionModalMessage');
const orderActionReasonWrap = document.getElementById('orderActionReasonWrap');
const orderActionReasonInput = document.getElementById('orderActionReasonInput');
const closeOrderActionModalBtn = document.getElementById('closeOrderActionModalBtn');
const cancelOrderActionBtn = document.getElementById('cancelOrderActionBtn');
const confirmOrderActionBtn = document.getElementById('confirmOrderActionBtn');

// DOM Elements: Farmer Inbound Orders Table & Controls
const incomingOrdersSection = document.getElementById('incomingOrdersSection');
const incomingOrdersHeading = document.getElementById('incomingOrdersHeading');
const farmerOrdersTable = document.getElementById('farmerOrdersTable');
const farmerOrdersTableBody = document.getElementById('farmerOrdersTableBody');
const farmerOrdersEmpty = document.getElementById('farmerOrdersEmpty');
const farmerOrdersLoading = document.getElementById('farmerOrdersLoading');
const farmerOrdersCountBadge = document.getElementById('farmerOrdersCountBadge');
const farmerOrdersPaginationInfo = document.getElementById('farmerOrdersPaginationInfo');
const farmerOrdersPageIndicator = document.getElementById('farmerOrdersPageIndicator');
const farmerOrdersPrevBtn = document.getElementById('farmerOrdersPrevBtn');
const farmerOrdersNextBtn = document.getElementById('farmerOrdersNextBtn');

// Status Filter Chips
const farmerChipAll = document.getElementById('farmerChipAll');
const farmerChipEscrowFunded = document.getElementById('farmerChipEscrowFunded');
const farmerChipInTransit = document.getElementById('farmerChipInTransit');
const farmerChipDelivered = document.getElementById('farmerChipDelivered');
const farmerChipCompleted = document.getElementById('farmerChipCompleted');
const farmerChipCancelled = document.getElementById('farmerChipCancelled');
const farmerChipDisputed = document.getElementById('farmerChipDisputed');

const farmerChips = [
  farmerChipAll,
  farmerChipEscrowFunded,
  farmerChipInTransit,
  farmerChipDelivered,
  farmerChipCompleted,
  farmerChipCancelled,
  farmerChipDisputed
];

// State Variables
let currentFarmerOrders = [];
let currentFarmerOrdersPage = 1;
const farmerOrdersPageSize = 20;
let totalFarmerOrders = 0;
let totalFarmerOrdersPages = 1;
let currentFarmerOrdersStatus = '';
let pendingOrderActionHandler = null;
let orderActionNeedsReason = false;
let isOrderActionSubmitting = false;

// Helper Functions
function escapeHtml(str) {
  if (str === null || str === undefined) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function formatPriceRs(val) {
  const num = parseFloat(val) || 0;
  return `Rs ${num.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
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

  const isSuccess = type === 'success';
  const isError = type === 'error';

  let toastTypeClass = '';
  let iconSvg = '';

  if (isSuccess) {
    toastTypeClass = 'toast-success';
    iconSvg = `<svg width="20" height="20" fill="none" stroke="currentColor" viewBox="0 0 24 24" class="flex-shrink-0">
      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"></path>
    </svg>`;
  } else if (isError) {
    toastTypeClass = 'toast-error';
    iconSvg = `<svg width="20" height="20" fill="none" stroke="currentColor" viewBox="0 0 24 24" class="flex-shrink-0">
      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path>
    </svg>`;
  } else {
    iconSvg = `<svg width="20" height="20" fill="none" stroke="currentColor" viewBox="0 0 24 24" class="flex-shrink-0">
      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path>
    </svg>`;
  }

  const toast = document.createElement('div');
  toast.className = `toast-banner ${toastTypeClass}`;
  toast.setAttribute('role', 'alert');
  toast.innerHTML = `
    <div class="toast-content">
      ${iconSvg}
      <div class="toast-text">${escapeHtml(message)}</div>
    </div>
    <button type="button" class="toast-dismiss" aria-label="Dismiss notification">
      <svg width="16" height="16" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/>
      </svg>
    </button>
  `;

  const dismissBtn = toast.querySelector('.toast-dismiss');
  if (dismissBtn) {
    dismissBtn.addEventListener('click', () => toast.remove());
  }

  toastContainer.appendChild(toast);
  setTimeout(() => {
    if (toast.parentElement) toast.remove();
  }, 4500);
}

function handleLogout() {
  sessionStorage.removeItem('agrigrid_token');
  sessionStorage.removeItem('agrigrid_user');
  window.location.replace('index.html');
}

function initUserProfile() {
  if (currentUser) {
    const role = currentUser.role || 'farmer';
    if (role === 'farmer') {
      if (navFarmerConsole) navFarmerConsole.classList.remove('hidden');
      if (navFarmerOrders) navFarmerOrders.classList.remove('hidden');
      if (navMarketplaceLink) navMarketplaceLink.classList.remove('hidden');
    }

    const username = currentUser.username || 'Farmer';
    const farmName = currentUser.farm_name || currentUser.farm || (currentUser.farmer_id ? `My Farm #${currentUser.farmer_id}` : 'My Farm');

    if (headerUsername) headerUsername.textContent = username;
    if (headerFarmNameDisplay) headerFarmNameDisplay.textContent = farmName;
    if (userAvatar) userAvatar.textContent = username.charAt(0).toUpperCase();
  }
}

async function fetchFarmerWallet() {
  if (!farmerWalletBalance) return;
  try {
    const res = await fetch(`${API_BASE_URL}/farmer/wallet`, {
      headers: getAuthHeaders()
    });
    if (!res.ok) {
      farmerWalletBalance.textContent = 'Rs —';
      return;
    }
    const data = await res.json().catch(() => null);
    if (data && data.success && data.data && typeof data.data.balance_pkr === 'number') {
      const formatted = Number(data.data.balance_pkr).toLocaleString('en-US', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
      });
      farmerWalletBalance.textContent = `Rs ${formatted}`;
    } else {
      farmerWalletBalance.textContent = 'Rs —';
    }
  } catch (e) {
    farmerWalletBalance.textContent = 'Rs —';
  }
}

function setupEventListeners() {
  if (logoutBtn) {
    logoutBtn.addEventListener('click', handleLogout);
  }

  // Farmer Inbound Order Status Filter Chips
  const FILTER_STATUS_LABELS = {
    '': 'All',
    Escrow_Funded: 'Escrow Funded',
    In_Transit: 'In Transit',
    Delivered: 'Delivered',
    Completed: 'Completed',
    Cancelled: 'Cancelled',
    Disputed: 'Disputed'
  };
  farmerChips.forEach(chip => {
    if (chip) {
      const val = chip.getAttribute('data-status') || '';
      if (Object.prototype.hasOwnProperty.call(FILTER_STATUS_LABELS, val)) {
        chip.textContent = FILTER_STATUS_LABELS[val];
      }
      chip.addEventListener('click', () => {
        farmerChips.forEach(c => c && c.classList.remove('active'));
        chip.classList.add('active');
        currentFarmerOrdersStatus = chip.getAttribute('data-status') || '';
        loadFarmerOrders(1);
      });
    }
  });

  // Farmer Inbound Orders Pagination
  if (farmerOrdersPrevBtn) {
    farmerOrdersPrevBtn.addEventListener('click', () => {
      if (currentFarmerOrdersPage > 1) loadFarmerOrders(currentFarmerOrdersPage - 1);
    });
  }
  if (farmerOrdersNextBtn) {
    farmerOrdersNextBtn.addEventListener('click', () => {
      if (currentFarmerOrdersPage < totalFarmerOrdersPages) loadFarmerOrders(currentFarmerOrdersPage + 1);
    });
  }

  // Reusable Order Action Modal dismissal and submission
  if (closeOrderActionModalBtn) {
    closeOrderActionModalBtn.addEventListener('click', closeOrderActionModal);
  }
  if (cancelOrderActionBtn) {
    cancelOrderActionBtn.addEventListener('click', closeOrderActionModal);
  }
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.addEventListener('click', submitOrderActionModal);
  }
  if (orderActionReasonInput) {
    orderActionReasonInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        submitOrderActionModal();
      }
    });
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
}

function getOrderStatusClass(status) {
  const norm = (status || '').toLowerCase().trim();
  if (norm === 'escrow_funded') return 'escrow-funded';
  if (norm === 'in_transit') return 'in-transit';
  if (norm === 'delivered') return 'delivered';
  if (norm === 'completed') return 'completed';
  if (norm === 'cancelled') return 'cancelled';
  if (norm === 'disputed') return 'disputed';
  return 'active';
}

function getUnifiedOrderStatusDisplay(orderStatus, deliveryStatus, hasDelivery) {
  const status = String(orderStatus || '').trim();
  const delStatus = deliveryStatus ? String(deliveryStatus).trim() : '';

  if (status === 'Completed') {
    return { label: 'Completed', cssClass: 'completed' };
  }
  if (status === 'Cancelled') {
    return { label: 'Cancelled', cssClass: 'cancelled' };
  }
  if (status === 'Disputed') {
    return { label: 'Disputed', cssClass: 'disputed' };
  }
  if (status === 'Delivered') {
    return { label: 'Delivered', cssClass: 'delivered' };
  }
  if (status === 'In_Transit') {
    if (delStatus === 'Picked_Up') {
      return { label: 'Picked Up', cssClass: 'in-transit' };
    }
    return { label: 'In Transit', cssClass: 'in-transit' };
  }
  if (status === 'Escrow_Funded') {
    if (hasDelivery) {
      return { label: 'Transporter Assigned', cssClass: 'escrow-funded' };
    }
    return { label: 'Awaiting Transporter', cssClass: 'escrow-funded' };
  }

  return {
    label: status ? status.replace(/_/g, ' ') : 'Unknown',
    cssClass: getOrderStatusClass(status)
  };
}

function formatShortTimestamp(isoStr) {
  if (!isoStr) return '—';
  return String(isoStr).replace('T', ' ').substring(0, 16);
}

async function loadFarmerOrders(page = 1) {
  if (!farmerOrdersTableBody) return;
  currentFarmerOrdersPage = page;
  showFarmerOrdersLoading(true);

  try {
    let url = `${API_BASE_URL}/orders/farmer?page=${page}&limit=${farmerOrdersPageSize}`;
    if (currentFarmerOrdersStatus) {
      url += `&status=${encodeURIComponent(currentFarmerOrdersStatus)}`;
    }

    const response = await fetch(url, {
      method: 'GET',
      headers: getAuthHeaders()
    });
    const resData = await response.json().catch(() => null);

    if (response.ok && resData && resData.success) {
      currentFarmerOrders = resData.data || [];
      totalFarmerOrders = resData.total !== undefined ? resData.total : currentFarmerOrders.length;
      totalFarmerOrdersPages = Math.max(1, Math.ceil(totalFarmerOrders / farmerOrdersPageSize));

      renderFarmerOrdersTable(currentFarmerOrders);
      updateFarmerOrdersPagination();
    } else {
      const err = resData?.error || 'Failed to retrieve inbound orders.';
      showToast(err, 'error');
      renderFarmerOrdersTable([]);
    }
  } catch (err) {
    console.error('Load farmer orders error:', err);
    showToast(`Network error reaching ${API_BASE_URL}. Ensure backend is active.`, 'error');
    renderFarmerOrdersTable([]);
  } finally {
    showFarmerOrdersLoading(false);
    fetchFarmerWallet();
  }
}

function showFarmerOrdersLoading(isLoading) {
  if (isLoading) {
    if (farmerOrdersLoading) farmerOrdersLoading.classList.remove('hidden');
    if (farmerOrdersEmpty) farmerOrdersEmpty.classList.add('hidden');
  } else {
    if (farmerOrdersLoading) farmerOrdersLoading.classList.add('hidden');
  }
}

function renderFarmerOrdersTable(orders) {
  if (!farmerOrdersTableBody) return;
  farmerOrdersTableBody.innerHTML = '';

  if (farmerOrdersCountBadge) {
    farmerOrdersCountBadge.textContent = `${totalFarmerOrders} Orders`;
  }

  if (!orders || orders.length === 0) {
    if (farmerOrdersEmpty) farmerOrdersEmpty.classList.remove('hidden');
    return;
  }

  if (farmerOrdersEmpty) farmerOrdersEmpty.classList.add('hidden');

  orders.forEach(order => {
    const orderId = order.order_id || order.id;
    const orderNumber = order.order_number || `ORD-${orderId}`;
    const buyerName = order.buyer_company_name || (order.buyer_id ? `Buyer #${order.buyer_id}` : 'Buyer');
    const cropName = order.crop_name || 'Crop';
    const batchId = order.batch_id || `BATCH-${order.listing_id || '0'}`;
    const qty = parseFloat(order.ordered_quantity_kg) || 0;
    const qtyKg = qty.toLocaleString('en-US');
    const pricePerKg = parseFloat(order.agreed_price_per_kg) || 0;
    const unitPrice = formatPriceRs(pricePerKg);
    const totalPkr = parseFloat(order.total_amount_pkr) || 0;
    const totalPrice = formatPriceRs(totalPkr);
    const dest = order.destination_warehouse || '—';
    const maxTemp = order.max_temperature_celsius !== undefined && order.max_temperature_celsius !== null
      ? `${parseFloat(order.max_temperature_celsius).toFixed(1)}°C`
      : 'Standard';
    const rawStatus = order.order_status;
    const deliveryStatus = order.delivery_status || null;
    const transporterName = order.transporter_name || null;
    const hasDelivery = Boolean(deliveryStatus || transporterName);
    const unifiedBadge = getUnifiedOrderStatusDisplay(rawStatus, deliveryStatus, hasDelivery);
    const isTempBreached = Boolean(order.temperature_breach);
    const createdDate = formatShortTimestamp(order.created_at);
    const pickedUpDate = order.picked_up_at ? formatShortTimestamp(order.picked_up_at) : null;
    const deliveredDate = order.delivered_at ? formatShortTimestamp(order.delivered_at) : null;

    const canCancel = (rawStatus === 'Escrow_Funded');
    const canDispute = (rawStatus === 'Delivered' || rawStatus === 'In_Transit');

    let actionsHtml = '<span class="cell-price-na">—</span>';
    if (canCancel || canDispute) {
      actionsHtml = '<div class="action-group">';
      if (canCancel) {
        actionsHtml += `<button type="button" class="btn-order-action cancel" onclick="handleFarmerCancelOrder(${orderId}, '${escapeHtml(orderNumber)}')">Cancel</button>`;
      }
      if (canDispute) {
        actionsHtml += `<button type="button" class="btn-order-action dispute" onclick="handleFarmerDisputeOrder(${orderId}, '${escapeHtml(orderNumber)}')">Dispute</button>`;
      }
      actionsHtml += '</div>';
    }

    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td class="cell-id mono">${escapeHtml(orderNumber)}</td>
      <td class="crop-name">${escapeHtml(buyerName)}</td>
      <td>
        <div class="crop-name" style="color: var(--clay);">${escapeHtml(cropName)}</div>
        <div class="cell-batch">${escapeHtml(batchId)}</div>
      </td>
      <td>
        <span class="cell-value">${qtyKg}</span>
        <span class="cell-unit">kg</span>
      </td>
      <td class="cell-price">${unitPrice}</td>
      <td class="cell-price" style="font-weight: 700;">${totalPrice}</td>
      <td class="cell-date"></td>
      <td class="mono cell-date">${escapeHtml(maxTemp)}</td>
      <td><span class="status ${unifiedBadge.cssClass}">${escapeHtml(unifiedBadge.label)}</span></td>
      <td class="cell-date mono">${escapeHtml(createdDate)}</td>
      <td class="cell-actions">${actionsHtml}</td>
    `;

    // Destination cell + optional assigned transporter name sub-line
    const destCell = tr.children[6];
    if (destCell) {
      const destLine = document.createElement('div');
      destLine.style.maxWidth = '135px';
      destLine.style.overflow = 'hidden';
      destLine.style.textOverflow = 'ellipsis';
      destLine.style.whiteSpace = 'nowrap';
      destLine.title = dest;
      destLine.textContent = dest;
      destCell.appendChild(destLine);

      if (transporterName) {
        const transporterLine = document.createElement('div');
        transporterLine.className = 'cell-batch';
        transporterLine.style.maxWidth = '135px';
        transporterLine.style.overflow = 'hidden';
        transporterLine.style.textOverflow = 'ellipsis';
        transporterLine.style.whiteSpace = 'nowrap';
        transporterLine.title = `Transporter: ${transporterName}`;
        transporterLine.textContent = `Transporter: ${transporterName}`;
        destCell.appendChild(transporterLine);
      }
    }

    // Preserve breach indicator under Max Temp cell only when breached (keeps Status cell strictly 1 pill)
    const maxTempCell = tr.children[7];
    if (maxTempCell && isTempBreached) {
      const breachBadge = document.createElement('span');
      breachBadge.className = 'status disputed';
      breachBadge.style.marginTop = '4px';
      breachBadge.textContent = 'Temp Breach';
      maxTempCell.appendChild(document.createElement('br'));
      maxTempCell.appendChild(breachBadge);
    }

    // Received & settled quantities detail line when recorded (Part B)
    const qtyCell = tr.children[3];
    if (qtyCell) {
      const qtyParts = [];
      if (order.received_quantity_kg !== null && order.received_quantity_kg !== undefined) {
        qtyParts.push(`Received: ${Number(order.received_quantity_kg).toLocaleString('en-US', { maximumFractionDigits: 2 })} kg`);
      }
      if (order.settled_quantity_kg !== null && order.settled_quantity_kg !== undefined) {
        qtyParts.push(`Settled: ${Number(order.settled_quantity_kg).toLocaleString('en-US', { maximumFractionDigits: 2 })} kg`);
      }
      if (qtyParts.length > 0) {
        const qtyDetail = document.createElement('div');
        qtyDetail.className = 'cell-batch';
        qtyDetail.textContent = qtyParts.join(' · ');
        qtyCell.appendChild(qtyDetail);
      }
    }

    // Increment 4 Phase 3: Delivery fee display inside Total (PKR) cell using textContent only
    const totalCell = tr.children[5];
    if (totalCell) {
      const feeLine = document.createElement('div');
      feeLine.className = 'cell-batch';
      feeLine.style.marginTop = '4px';
      feeLine.style.fontWeight = '400';

      if (order.delivery_fee_pkr !== null && order.delivery_fee_pkr !== undefined) {
        feeLine.textContent = `Fee: ${formatFeeRs(order.delivery_fee_pkr)}`;
      } else {
        const naSpan = document.createElement('span');
        naSpan.className = 'cell-price-na';
        naSpan.textContent = 'No fee posted';
        feeLine.appendChild(naSpan);
      }
      totalCell.appendChild(feeLine);
    }

    const timelineCell = tr.children[9];
    if (timelineCell) {
      if (pickedUpDate) {
        const pickupLine = document.createElement('div');
        pickupLine.className = 'cell-batch mono';
        pickupLine.textContent = `Picked up: ${pickedUpDate}`;
        timelineCell.appendChild(pickupLine);
      }

      if (deliveredDate) {
        const deliveredLine = document.createElement('div');
        deliveredLine.className = 'cell-batch mono';
        deliveredLine.textContent = `Delivered: ${deliveredDate}`;
        timelineCell.appendChild(deliveredLine);
      }
    }

    farmerOrdersTableBody.appendChild(tr);
  });
}

function updateFarmerOrdersPagination() {
  if (farmerOrdersPaginationInfo) {
    if (totalFarmerOrders === 0) {
      farmerOrdersPaginationInfo.textContent = 'No orders to show';
    } else {
      const start = (currentFarmerOrdersPage - 1) * farmerOrdersPageSize + 1;
      const end = Math.min(currentFarmerOrdersPage * farmerOrdersPageSize, totalFarmerOrders);
      farmerOrdersPaginationInfo.textContent = `Showing ${start} to ${end} of ${totalFarmerOrders} orders`;
    }
  }

  if (farmerOrdersPageIndicator) {
    farmerOrdersPageIndicator.textContent = `Page ${currentFarmerOrdersPage} of ${totalFarmerOrdersPages}`;
  }

  if (farmerOrdersPrevBtn) farmerOrdersPrevBtn.disabled = currentFarmerOrdersPage <= 1;
  if (farmerOrdersNextBtn) farmerOrdersNextBtn.disabled = currentFarmerOrdersPage >= totalFarmerOrdersPages;
}

function closeOrderActionModal() {
  if (!orderActionModal) return;
  orderActionModal.classList.add('hidden');
  if (orderActionModalAlert) {
    orderActionModalAlert.classList.add('hidden');
    orderActionModalAlert.textContent = '';
  }
  if (orderActionReasonWrap) orderActionReasonWrap.classList.add('hidden');
  if (orderActionReasonInput) orderActionReasonInput.value = '';
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.disabled = false;
    confirmOrderActionBtn.textContent = 'Confirm';
    confirmOrderActionBtn.className = 'btn small';
  }
  pendingOrderActionHandler = null;
  orderActionNeedsReason = false;
  isOrderActionSubmitting = false;
}

function openOrderActionModal({ title, message, needsReason = false, confirmLabel = 'Confirm', confirmClass = 'btn small', onAction }) {
  if (!orderActionModal) return;
  pendingOrderActionHandler = onAction;
  orderActionNeedsReason = needsReason;
  isOrderActionSubmitting = false;

  if (orderActionModalTitle) orderActionModalTitle.textContent = title;
  if (orderActionModalMessage) orderActionModalMessage.textContent = message;
  if (orderActionModalAlert) {
    orderActionModalAlert.classList.add('hidden');
    orderActionModalAlert.textContent = '';
  }
  if (orderActionReasonWrap) {
    orderActionReasonWrap.classList.toggle('hidden', !needsReason);
  }
  if (orderActionReasonInput) {
    orderActionReasonInput.value = '';
  }
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.disabled = false;
    confirmOrderActionBtn.textContent = confirmLabel;
    confirmOrderActionBtn.className = confirmClass;
  }

  orderActionModal.classList.remove('hidden');
  if (needsReason && orderActionReasonInput) {
    orderActionReasonInput.focus();
  } else if (confirmOrderActionBtn) {
    confirmOrderActionBtn.focus();
  }
}

async function submitOrderActionModal() {
  if (isOrderActionSubmitting || typeof pendingOrderActionHandler !== 'function') return;

  let reason = '';
  if (orderActionNeedsReason) {
    reason = orderActionReasonInput ? orderActionReasonInput.value : '';
    if (!reason || !reason.trim()) {
      if (orderActionModalAlert) {
        orderActionModalAlert.textContent = 'Please describe the reason for disputing this delivery.';
        orderActionModalAlert.classList.remove('hidden');
      }
      if (orderActionReasonInput) orderActionReasonInput.focus();
      return;
    }
  }

  const handler = pendingOrderActionHandler;
  isOrderActionSubmitting = true;
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.disabled = true;
    confirmOrderActionBtn.textContent = 'Processing...';
  }

  try {
    await handler(reason.trim());
  } finally {
    closeOrderActionModal();
  }
}

window.handleFarmerCancelOrder = function(orderId, orderNumber) {
  openOrderActionModal({
    title: 'Cancel Inbound Order',
    message: `Are you sure you want to cancel inbound order ${orderNumber}?\nEscrow funds will be refunded to the buyer and the listing inventory restored.`,
    needsReason: false,
    confirmLabel: 'Cancel Order',
    confirmClass: 'btn-danger',
    onAction: async () => {
      try {
        const resp = await fetch(`${API_BASE_URL}/orders/${orderId}/cancel`, {
          method: 'POST',
          headers: getAuthHeaders(),
          body: JSON.stringify({ reason: 'Farmer rejected or unable to fulfill order' })
        });
        const resData = await resp.json().catch(() => null);
        if (resp.ok && resData && resData.success) {
          showToast(resData.message || 'Order cancelled successfully. Funds refunded and crop restored to catalog.', 'success');
          loadFarmerOrders(currentFarmerOrdersPage);
          fetchFarmerWallet();
        } else {
          const err = resData?.error || resData?.message || 'Failed to cancel order.';
          showToast(err, 'error');
          loadFarmerOrders(currentFarmerOrdersPage);
        }
      } catch (e) {
        console.error('Cancel order error:', e);
        showToast('Network error while cancelling order.', 'error');
        loadFarmerOrders(currentFarmerOrdersPage);
      }
    }
  });
};

window.handleFarmerDisputeOrder = function(orderId, orderNumber) {
  openOrderActionModal({
    title: `Dispute Order ${orderNumber}`,
    message: `Dispute Order ${orderNumber}:\nPlease describe the reason for disputing this delivery:`,
    needsReason: true,
    confirmLabel: 'Submit Dispute',
    confirmClass: 'btn small',
    onAction: async (reason) => {
      try {
        const resp = await fetch(`${API_BASE_URL}/orders/${orderId}/dispute`, {
          method: 'POST',
          headers: getAuthHeaders(),
          body: JSON.stringify({ reason })
        });
        const resData = await resp.json().catch(() => null);
        if (resp.ok && resData && resData.success) {
          showToast(resData.message || 'Dispute registered. Escrow funds have been frozen.', 'success');
          loadFarmerOrders(currentFarmerOrdersPage);
          fetchFarmerWallet();
        } else {
          const err = resData?.error || resData?.message || 'Failed to dispute order.';
          showToast(err, 'error');
          loadFarmerOrders(currentFarmerOrdersPage);
        }
      } catch (e) {
        console.error('Dispute order error:', e);
        showToast('Network error while disputing order.', 'error');
        loadFarmerOrders(currentFarmerOrdersPage);
      }
    }
  });
};

// Lifecycle Initialization
document.addEventListener('DOMContentLoaded', () => {
  initUserProfile();
  if (farmerOrdersPaginationInfo) farmerOrdersPaginationInfo.textContent = 'No orders to show';
  setupEventListeners();
  fetchFarmerWallet();
  loadFarmerOrders(1);
});
