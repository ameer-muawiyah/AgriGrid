/**
 * AgriGrid — Buyer Orders Controller
 * Dedicated orders management page for buyers.
 */

const API_BASE_URL = 'http://127.0.0.1:5000/api';

// =========================================================================
// 1. AUTH GUARD & SESSION VALIDATION (PD-R2)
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
} else if (currentUser && currentUser.role !== 'buyer') {
  window.location.replace('index.html');
}

function getAuthHeaders() {
  return {
    'Content-Type': 'application/json',
    'Authorization': `Bearer ${sessionStorage.getItem('agrigrid_token')}`
  };
}

// DOM Elements: Identity & Navigation
const headerCompanyNameDisplay = document.getElementById('headerCompanyNameDisplay');
const headerLocationDisplay = document.getElementById('headerLocationDisplay');
const headerRoleBadge = document.getElementById('headerRoleBadge');
const headerWalletBalance = document.getElementById('headerWalletBalance');
const headerWalletPill = document.getElementById('headerWalletPill');
const buyerAvatar = document.getElementById('buyerAvatar');
const buyerLogoutBtn = document.getElementById('buyerLogoutBtn');

const buyerNavMarketplace = document.getElementById('buyerNavMarketplace');
const buyerNavOrders = document.getElementById('buyerNavOrders');
const toastContainer = document.getElementById('toastContainer');

// DOM Elements: Reusable Order Action Confirmation Modal
const orderActionModal = document.getElementById('orderActionModal');
const orderActionModalTitle = document.getElementById('orderActionModalTitle');
const orderActionModalMessage = document.getElementById('orderActionModalMessage');
const closeOrderActionModalBtn = document.getElementById('closeOrderActionModalBtn');
const cancelOrderActionBtn = document.getElementById('cancelOrderActionBtn');
const confirmOrderActionBtn = document.getElementById('confirmOrderActionBtn');

// DOM Elements: Buyer Orders Table & Controls
const buyerOrdersTable = document.getElementById('buyerOrdersTable');
const buyerOrdersTableBody = document.getElementById('buyerOrdersTableBody');
const buyerOrdersEmpty = document.getElementById('buyerOrdersEmpty');
const buyerOrdersLoading = document.getElementById('buyerOrdersLoading');
const buyerOrdersCountBadge = document.getElementById('buyerOrdersCountBadge');
const buyerOrdersPaginationInfo = document.getElementById('buyerOrdersPaginationInfo');
const buyerOrdersPageIndicator = document.getElementById('buyerOrdersPageIndicator');
const buyerOrdersPrevBtn = document.getElementById('buyerOrdersPrevBtn');
const buyerOrdersNextBtn = document.getElementById('buyerOrdersNextBtn');

// Status Filter Chips
const buyerChipAll = document.getElementById('buyerChipAll');
const buyerChipEscrowFunded = document.getElementById('buyerChipEscrowFunded');
const buyerChipInTransit = document.getElementById('buyerChipInTransit');
const buyerChipDelivered = document.getElementById('buyerChipDelivered');
const buyerChipCompleted = document.getElementById('buyerChipCompleted');
const buyerChipCancelled = document.getElementById('buyerChipCancelled');
const buyerChipDisputed = document.getElementById('buyerChipDisputed');

const buyerChips = [
  buyerChipAll,
  buyerChipEscrowFunded,
  buyerChipInTransit,
  buyerChipDelivered,
  buyerChipCompleted,
  buyerChipCancelled,
  buyerChipDisputed
];

// State Variables
let currentBuyerOrders = [];
let currentBuyerOrdersPage = 1;
const buyerOrdersPageSize = 20;
let totalBuyerOrders = 0;
let totalBuyerOrdersPages = 1;
let currentBuyerOrdersStatus = '';
let pendingBuyerOrderActionHandler = null;
let isBuyerOrderActionSubmitting = false;
let activeConfirmModalSeq = 0;
let activeModalSeq = 0;
let activeModalConfirmLabel = 'Confirm';
let raiseFeeWrap = null;
let raiseFeeInfoText = null;
let raiseFeeInput = null;
let activeModalShowsReceivedQty = false;
const confirmReceivedQuantityWrap = document.getElementById('confirmReceivedQuantityWrap');
const confirmReceivedQuantityInput = document.getElementById('confirmReceivedQuantityInput');

function ensureOrderActionModalAlert() {
  if (!orderActionModal) return null;
  let alertEl = document.getElementById('orderActionModalAlert');
  if (!alertEl && orderActionModalMessage && orderActionModalMessage.parentElement) {
    alertEl = document.createElement('div');
    alertEl.id = 'orderActionModalAlert';
    alertEl.className = 'modal-alert hidden';
    alertEl.setAttribute('role', 'alert');
    orderActionModalMessage.parentElement.insertBefore(alertEl, orderActionModalMessage);
  }
  return alertEl;
}

function ensureRaiseFeeModalControls() {
  if (!orderActionModal || !orderActionModalMessage || !orderActionModalMessage.parentElement) return null;
  if (!raiseFeeWrap) {
    raiseFeeWrap = document.createElement('div');
    raiseFeeWrap.className = 'form-field hidden';
    raiseFeeWrap.style.marginTop = '14px';
    raiseFeeWrap.style.marginBottom = '0';

    raiseFeeInfoText = document.createElement('div');
    raiseFeeInfoText.className = 'field-hint';
    raiseFeeInfoText.style.marginBottom = '8px';

    const label = document.createElement('label');
    label.textContent = 'New Delivery Fee (PKR)';

    raiseFeeInput = document.createElement('input');
    raiseFeeInput.type = 'number';
    raiseFeeInput.step = '1';
    raiseFeeInput.min = '1';
    raiseFeeInput.placeholder = 'Enter delivery fee (PKR)';
    raiseFeeInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        submitBuyerOrderActionModal();
      }
    });

    raiseFeeWrap.appendChild(raiseFeeInfoText);
    raiseFeeWrap.appendChild(label);
    raiseFeeWrap.appendChild(raiseFeeInput);
    orderActionModalMessage.parentElement.appendChild(raiseFeeWrap);
  }
  return raiseFeeWrap;
}

// Crop Taxonomy & Emojis
function getCropEmoji(cropName) {
  const map = {
    'wheat': '🌾',
    'rice': '🌾',
    'tomato': '🍅',
    'potato': '🥔',
    'cotton': '🌱',
    'maize': '🌽',
    'corn': '🌽',
    'sugarcane': '🎋'
  };
  return map[(cropName || '').toLowerCase()] || '🌱';
}

function escapeHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

function formatPriceRs(val) {
  const num = parseFloat(val) || 0;
  return `Rs ${num.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function formatTotalRs(val) {
  const num = parseFloat(val) || 0;
  return `Rs ${Math.round(num).toLocaleString('en-US')}`;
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

function initHeaderProfile() {
  if (!currentUser) return;

  const role = currentUser.role || 'buyer';
  if (role === 'buyer') {
    if (buyerNavMarketplace) buyerNavMarketplace.classList.remove('hidden');
    if (buyerNavOrders) buyerNavOrders.classList.remove('hidden');

    const company = currentUser.company_name || currentUser.username || 'My Company';
    if (headerCompanyNameDisplay) headerCompanyNameDisplay.textContent = company;
    if (headerLocationDisplay) headerLocationDisplay.textContent = '';
    if (headerRoleBadge) headerRoleBadge.textContent = 'Buyer';

    const rawBalance = currentUser.wallet_balance_pkr !== undefined ? currentUser.wallet_balance_pkr : 500000.0;
    const formattedBalance = `Rs ${Math.round(parseFloat(rawBalance)).toLocaleString('en-US')}`;
    if (headerWalletBalance) headerWalletBalance.textContent = formattedBalance;

    if (buyerAvatar) {
      buyerAvatar.textContent = company.charAt(0).toUpperCase();
    }
  }
}

// Logout Action
if (buyerLogoutBtn) {
  buyerLogoutBtn.addEventListener('click', async () => {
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

function showToast(message, type = 'info') {
  const container = document.getElementById('toastContainer');
  if (!container) return;

  const toast = document.createElement('div');
  const toastClass = type === 'error' ? 'toast-banner toast-error' : 'toast-banner toast-success';
  toast.className = toastClass;

  const iconSvg = type === 'error'
    ? `<svg width="20" height="20" fill="none" stroke="currentColor" viewBox="0 0 24 24" class="flex-shrink-0">
         <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path>
       </svg>`
    : `<svg width="20" height="20" fill="none" stroke="currentColor" viewBox="0 0 24 24" class="flex-shrink-0">
         <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"></path>
       </svg>`;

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

  container.appendChild(toast);
  setTimeout(() => {
    if (toast.parentElement) toast.remove();
  }, 4000);
}

function getBuyerOrderStatusClass(status) {
  const s = (status || '').toLowerCase().replace(/_/g, '-');
  if (s.includes('escrow')) return 'escrow-funded';
  if (s.includes('transit')) return 'in-transit';
  if (s.includes('deliver')) return 'delivered';
  if (s.includes('complet')) return 'completed';
  if (s.includes('cancel')) return 'cancelled';
  if (s.includes('disput')) return 'disputed';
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
    cssClass: getBuyerOrderStatusClass(status)
  };
}

function formatShortTimestamp(isoStr) {
  if (!isoStr) return '—';
  return String(isoStr).replace('T', ' ').substring(0, 16);
}

async function fetchBuyerOrders(page = 1) {
  if (!buyerOrdersTableBody) return;
  currentBuyerOrdersPage = page;
  showBuyerOrdersLoading(true);

  try {
    let url = `${API_BASE_URL}/orders/buyer?page=${page}&limit=${buyerOrdersPageSize}`;
    if (currentBuyerOrdersStatus) {
      url += `&status=${encodeURIComponent(currentBuyerOrdersStatus)}`;
    }

    const response = await fetch(url, {
      method: 'GET',
      headers: getAuthHeaders()
    });

    if (response.status === 401) {
      showToast('Session expired. Please log in again.', 'error');
      sessionStorage.removeItem('agrigrid_token');
      setTimeout(() => window.location.replace('index.html'), 1200);
      return;
    }

    if (response.status === 403) {
      showToast('Access denied to procurement orders.', 'error');
      return;
    }

    const resData = await response.json().catch(() => null);

    if (response.ok && resData && resData.success) {
      currentBuyerOrders = resData.data || [];
      totalBuyerOrders = resData.total !== undefined ? resData.total : currentBuyerOrders.length;
      totalBuyerOrdersPages = Math.max(1, Math.ceil(totalBuyerOrders / buyerOrdersPageSize));

      renderBuyerOrdersTable(currentBuyerOrders);
      updateBuyerOrdersPagination();
    } else {
      const err = resData?.error || 'Failed to retrieve procurement orders.';
      showToast(err, 'error');
      renderBuyerOrdersTable([]);
    }
  } catch (err) {
    console.error('Fetch buyer orders error:', err);
    showToast(`Network error reaching ${API_BASE_URL}. Ensure backend is active.`, 'error');
    renderBuyerOrdersTable([]);
  } finally {
    showBuyerOrdersLoading(false);
  }
}

function showBuyerOrdersLoading(isLoading) {
  if (isLoading) {
    if (buyerOrdersLoading) buyerOrdersLoading.classList.remove('hidden');
    if (buyerOrdersEmpty) buyerOrdersEmpty.classList.add('hidden');
  } else {
    if (buyerOrdersLoading) buyerOrdersLoading.classList.add('hidden');
  }
}

function renderBuyerOrdersTable(orders) {
  if (!buyerOrdersTableBody) return;
  buyerOrdersTableBody.innerHTML = '';

  if (buyerOrdersCountBadge) {
    buyerOrdersCountBadge.textContent = `${totalBuyerOrders} Orders`;
  }

  if (!orders || orders.length === 0) {
    if (buyerOrdersEmpty) buyerOrdersEmpty.classList.remove('hidden');
    return;
  }

  if (buyerOrdersEmpty) buyerOrdersEmpty.classList.add('hidden');

  orders.forEach(order => {
    const orderId = order.order_id || order.id;
    const orderNumber = order.order_number || `ORD-${orderId}`;
    const cropName = order.crop_name || 'Produce';
    const batchId = order.batch_id || '—';
    const farmName = order.farm_name || (order.farmer_id ? `Farm #${order.farmer_id}` : 'Farm');
    const qty = parseFloat(order.ordered_quantity_kg) || 0;
    const pricePerKg = parseFloat(order.agreed_price_per_kg) || 0;
    const totalPkr = parseFloat(order.total_amount_pkr) || (qty * pricePerKg);
    const destination = order.destination_warehouse || '—';
    const maxTemp = order.max_temperature_celsius !== undefined && order.max_temperature_celsius !== null 
      ? `${parseFloat(order.max_temperature_celsius).toFixed(1)}°C` 
      : '—';
    const status = order.order_status || 'Escrow_Funded';
    const deliveryStatus = order.delivery_status || null;
    const transporterName = order.transporter_name || null;
    const hasDelivery = Boolean(deliveryStatus || transporterName);
    const unifiedBadge = getUnifiedOrderStatusDisplay(status, deliveryStatus, hasDelivery);
    const isTempBreached = Boolean(order.temperature_breach);
    const dateStr = formatShortTimestamp(order.created_at);
    const pickedUpDate = order.picked_up_at ? formatShortTimestamp(order.picked_up_at) : null;
    const deliveredDate = order.delivered_at ? formatShortTimestamp(order.delivered_at) : null;

    const tr = document.createElement('tr');
    const canRaiseFee = status === 'Escrow_Funded' && (deliveryStatus === null || deliveryStatus === undefined);

    tr.innerHTML = `
      <td class="cell-id mono">${escapeHtml(orderNumber)}</td>
      <td>
        <div class="cell-crop">
          <span class="crop-icon">${getCropEmoji(cropName)}</span>
          <div>
            <div class="crop-name">${escapeHtml(cropName)}</div>
            <div class="cell-batch">${escapeHtml(batchId)}</div>
          </div>
        </div>
      </td>
      <td class="crop-name">${escapeHtml(farmName)}</td>
      <td>
        <div>
          <span class="cell-value">${Math.round(qty).toLocaleString('en-US')}</span>
          <span class="cell-unit">kg</span>
        </div>
      </td>
      <td class="cell-price">${formatPriceRs(pricePerKg)} / kg</td>
      <td class="cell-price" style="font-weight: 700;">${formatPriceRs(totalPkr)}</td>
      <td class="cell-date"></td>
      <td class="mono cell-date">${escapeHtml(maxTemp)}</td>
      <td>
        <span class="status ${unifiedBadge.cssClass}">${escapeHtml(unifiedBadge.label)}</span>
      </td>
      <td class="cell-date mono">${escapeHtml(dateStr)}</td>
      <td class="cell-actions"></td>
    `;

    // Destination cell + optional assigned transporter name sub-line
    const destCell = tr.children[6];
    if (destCell) {
      const destLine = document.createElement('div');
      destLine.style.maxWidth = '135px';
      destLine.style.overflow = 'hidden';
      destLine.style.textOverflow = 'ellipsis';
      destLine.style.whiteSpace = 'nowrap';
      destLine.title = destination;
      destLine.textContent = destination;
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

    // Delivery Fee display inside Total (PKR) cell using textContent only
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

    // Actions cell (including Raise Fee ONLY when Escrow_Funded && delivery_status === null)
    const actionCell = tr.children[10];
    if (actionCell) {
      if (status === 'Escrow_Funded') {
        const group = document.createElement('div');
        group.className = 'action-group';

        if (canRaiseFee) {
          const raiseBtn = document.createElement('button');
          raiseBtn.type = 'button';
          raiseBtn.className = 'btn-order-action';
          raiseBtn.textContent = 'Raise Fee';
          raiseBtn.addEventListener('click', () => handleBuyerRaiseDeliveryFee(order));
          group.appendChild(raiseBtn);
        }

        const cancelBtn = document.createElement('button');
        cancelBtn.type = 'button';
        cancelBtn.className = 'btn-order-action cancel';
        cancelBtn.textContent = 'Cancel';
        cancelBtn.addEventListener('click', () => window.handleBuyerCancelOrder(orderId, orderNumber));
        group.appendChild(cancelBtn);

        const disputeBtn = document.createElement('button');
        disputeBtn.type = 'button';
        disputeBtn.className = 'btn-order-action dispute';
        disputeBtn.textContent = 'Dispute';
        disputeBtn.addEventListener('click', () => window.handleBuyerDisputeOrder(orderId, orderNumber));
        group.appendChild(disputeBtn);

        actionCell.appendChild(group);
      } else if (status === 'Delivered') {
        const group = document.createElement('div');
        group.className = 'action-group';

        const confirmBtn = document.createElement('button');
        confirmBtn.type = 'button';
        confirmBtn.className = 'btn-order-action confirm';
        confirmBtn.textContent = 'Confirm';
        confirmBtn.addEventListener('click', () => window.handleBuyerConfirmDelivery(orderId, orderNumber));
        group.appendChild(confirmBtn);

        const disputeBtn = document.createElement('button');
        disputeBtn.type = 'button';
        disputeBtn.className = 'btn-order-action dispute';
        disputeBtn.textContent = 'Dispute';
        disputeBtn.addEventListener('click', () => window.handleBuyerDisputeOrder(orderId, orderNumber));
        group.appendChild(disputeBtn);

        actionCell.appendChild(group);
      } else {
        const na = document.createElement('span');
        na.className = 'cell-price-na';
        na.textContent = '—';
        actionCell.appendChild(na);
      }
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

    buyerOrdersTableBody.appendChild(tr);
  });
}

function updateBuyerOrdersPagination() {
  if (buyerOrdersPaginationInfo) {
    if (totalBuyerOrders === 0) {
      buyerOrdersPaginationInfo.textContent = 'No orders to show';
    } else {
      const start = (currentBuyerOrdersPage - 1) * buyerOrdersPageSize + 1;
      const end = Math.min(currentBuyerOrdersPage * buyerOrdersPageSize, totalBuyerOrders);
      buyerOrdersPaginationInfo.textContent = `Showing ${start} to ${end} of ${totalBuyerOrders} orders`;
    }
  }

  if (buyerOrdersPageIndicator) {
    buyerOrdersPageIndicator.textContent = `Page ${currentBuyerOrdersPage} of ${totalBuyerOrdersPages}`;
  }

  if (buyerOrdersPrevBtn) buyerOrdersPrevBtn.disabled = currentBuyerOrdersPage <= 1;
  if (buyerOrdersNextBtn) buyerOrdersNextBtn.disabled = currentBuyerOrdersPage >= totalBuyerOrdersPages;
}

window.handleBuyerConfirmDelivery = function(orderId, orderNumber) {
  const matchedOrder = currentBuyerOrders.find((o) => (o.order_id || o.id) === orderId);
  const initialBreach = Boolean(matchedOrder && matchedOrder.temperature_breach);
  const maxAllowedStr = matchedOrder && matchedOrder.max_temperature_celsius !== null && matchedOrder.max_temperature_celsius !== undefined
    ? `${parseFloat(matchedOrder.max_temperature_celsius).toFixed(1)}°C`
    : null;

  const initialWarning = initialBreach
    ? `Cold-Chain Breach Warning: Temperature readings exceeded the allowed limit${maxAllowedStr ? ` (${maxAllowedStr})` : ''}. Review before releasing escrow funds — you may Dispute instead.`
    : '';

  const modalSeq = ++activeConfirmModalSeq;
  const hasFee = matchedOrder && matchedOrder.delivery_fee_pkr !== null && matchedOrder.delivery_fee_pkr !== undefined;
  const confirmMessage = hasFee
    ? `Confirm delivery of order ${orderNumber}?\nConfirming releases the crop amount to the farmer and the delivery fee (${formatFeeRs(matchedOrder.delivery_fee_pkr)}) to the transporter.`
    : `Confirm delivery of order ${orderNumber}? Escrow funds will be released to the farmer.`;

  openBuyerOrderActionModal({
    title: 'Confirm Delivery & Release Escrow',
    message: confirmMessage,
    warningMessage: initialWarning,
    showReceivedQty: true,
    confirmLabel: 'Confirm',
    confirmClass: 'btn small',
    onAction: async () => {
      try {
        const rawQty = confirmReceivedQuantityInput ? confirmReceivedQuantityInput.value.trim() : '';
        const fetchOpts = {
          method: 'POST',
          headers: getAuthHeaders()
        };
        if (rawQty !== '') {
          fetchOpts.body = JSON.stringify({ received_quantity_kg: Number(rawQty) });
        }
        const resp = await fetch(`${API_BASE_URL}/orders/${orderId}/confirm-delivery`, fetchOpts);
        const resData = await resp.json().catch(() => null);
        if (resp.ok && resData && resData.success) {
          const isAutoDisputed = resData.data && resData.data.order_status === 'Disputed';
          showToast(
            resData.message || (isAutoDisputed ? 'Order placed in dispute for platform review.' : 'Delivery confirmed and escrow funds released to farmer.'),
            isAutoDisputed ? 'error' : 'success'
          );
          fetchBuyerOrders(currentBuyerOrdersPage);
        } else {
          const err = resData?.error || resData?.message || 'Failed to confirm delivery.';
          showToast(err, 'error');
          fetchBuyerOrders(currentBuyerOrdersPage);
        }
      } catch (e) {
        console.error('Confirm delivery error:', e);
        showToast('Network error while confirming delivery.', 'error');
        fetchBuyerOrders(currentBuyerOrdersPage);
      }
    }
  });

  // Live check temperature summary for exact breach metrics while modal is open
  fetch(`${API_BASE_URL}/logistics/orders/${orderId}/temperature`, {
    method: 'GET',
    headers: getAuthHeaders()
  })
    .then((resp) => (resp.ok ? resp.json().catch(() => null) : null))
    .then((resData) => {
      if (modalSeq !== activeConfirmModalSeq || !orderActionModal || orderActionModal.classList.contains('hidden')) {
        return;
      }
      const alertEl = ensureOrderActionModalAlert();
      if (!alertEl || !resData || !resData.success || !resData.data) return;

      const t = resData.data;
      if (t.breach) {
        const peak = t.max_c !== null && t.max_c !== undefined ? `${parseFloat(t.max_c).toFixed(1)}°C` : 'above limit';
        const limit = t.max_temperature_celsius !== null && t.max_temperature_celsius !== undefined
          ? `${parseFloat(t.max_temperature_celsius).toFixed(1)}°C`
          : '—';
        alertEl.textContent = `Cold-Chain Breach Warning: Peak recorded temperature ${peak} exceeded allowed limit ${limit} (${t.reading_count ?? 0} reading${t.reading_count === 1 ? '' : 's'}). Review before releasing escrow funds.`;
        alertEl.classList.remove('hidden');
      } else {
        alertEl.textContent = '';
        alertEl.classList.add('hidden');
      }
    })
    .catch(() => {});
};

function closeBuyerOrderActionModal() {
  if (!orderActionModal) return;
  activeConfirmModalSeq += 1;
  activeModalSeq += 1;
  orderActionModal.classList.add('hidden');
  const alertEl = document.getElementById('orderActionModalAlert');
  if (alertEl) {
    alertEl.textContent = '';
    alertEl.classList.add('hidden');
  }
  if (raiseFeeWrap) raiseFeeWrap.classList.add('hidden');
  if (raiseFeeInfoText) raiseFeeInfoText.textContent = '';
  if (raiseFeeInput) raiseFeeInput.value = '';
  if (confirmReceivedQuantityWrap) confirmReceivedQuantityWrap.classList.add('hidden');
  if (confirmReceivedQuantityInput) confirmReceivedQuantityInput.value = '';
  activeModalShowsReceivedQty = false;
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.disabled = false;
    confirmOrderActionBtn.textContent = 'Confirm';
    confirmOrderActionBtn.className = 'btn small';
  }
  pendingBuyerOrderActionHandler = null;
  isBuyerOrderActionSubmitting = false;
}

function openBuyerOrderActionModal({ title, message, warningMessage = '', showRaiseFee = false, showReceivedQty = false, confirmLabel = 'Confirm', confirmClass = 'btn small', onAction }) {
  if (!orderActionModal) return;
  activeModalSeq += 1;
  pendingBuyerOrderActionHandler = onAction;
  isBuyerOrderActionSubmitting = false;
  activeModalConfirmLabel = confirmLabel;
  activeModalShowsReceivedQty = showReceivedQty;

  if (orderActionModalTitle) orderActionModalTitle.textContent = title;
  if (orderActionModalMessage) orderActionModalMessage.textContent = message;

  const alertEl = ensureOrderActionModalAlert();
  if (alertEl) {
    if (warningMessage) {
      alertEl.textContent = warningMessage;
      alertEl.classList.remove('hidden');
    } else {
      alertEl.textContent = '';
      alertEl.classList.add('hidden');
    }
  }

  ensureRaiseFeeModalControls();
  if (raiseFeeWrap) {
    raiseFeeWrap.classList.toggle('hidden', !showRaiseFee);
  }
  if (!showRaiseFee && raiseFeeInput) {
    raiseFeeInput.value = '';
  }

  if (confirmReceivedQuantityWrap) {
    confirmReceivedQuantityWrap.classList.toggle('hidden', !showReceivedQty);
  }
  if (confirmReceivedQuantityInput) {
    confirmReceivedQuantityInput.value = '';
  }

  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.disabled = false;
    confirmOrderActionBtn.textContent = confirmLabel;
    confirmOrderActionBtn.className = confirmClass;
  }

  orderActionModal.classList.remove('hidden');
  if (showRaiseFee && raiseFeeInput) {
    raiseFeeInput.focus();
  } else if (confirmOrderActionBtn) {
    confirmOrderActionBtn.focus();
  }
}

async function submitBuyerOrderActionModal() {
  if (isBuyerOrderActionSubmitting || typeof pendingBuyerOrderActionHandler !== 'function') return;

  if (activeModalShowsReceivedQty && confirmReceivedQuantityInput) {
    const rawQty = confirmReceivedQuantityInput.value.trim();
    if (rawQty !== '') {
      const parsedQty = Number(rawQty);
      if (!Number.isFinite(parsedQty) || parsedQty <= 0) {
        const alertEl = ensureOrderActionModalAlert();
        if (alertEl) {
          alertEl.textContent = 'Received quantity must be a valid amount.';
          alertEl.classList.remove('hidden');
        }
        confirmReceivedQuantityInput.focus();
        return;
      }
    }
  }

  const handler = pendingBuyerOrderActionHandler;
  isBuyerOrderActionSubmitting = true;
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.disabled = true;
    confirmOrderActionBtn.textContent = 'Processing...';
  }

  let shouldClose = true;
  try {
    const result = await handler();
    if (result === false) {
      shouldClose = false;
    }
  } finally {
    isBuyerOrderActionSubmitting = false;
    if (shouldClose) {
      closeBuyerOrderActionModal();
    } else if (confirmOrderActionBtn) {
      confirmOrderActionBtn.disabled = false;
      confirmOrderActionBtn.textContent = activeModalConfirmLabel;
    }
  }
}

async function handleBuyerRaiseDeliveryFee(order) {
  const orderId = order.order_id || order.id;
  const orderNumber = order.order_number || `ORD-${orderId}`;
  const hasFee = order.delivery_fee_pkr !== null && order.delivery_fee_pkr !== undefined;
  const currentFeeLabel = hasFee ? formatFeeRs(order.delivery_fee_pkr) : 'No fee posted';

  openBuyerOrderActionModal({
    title: 'Raise Delivery Fee',
    message: `Set a higher transporter delivery fee for order ${orderNumber} before a transporter claims it.`,
    showRaiseFee: true,
    confirmLabel: 'Update Fee',
    confirmClass: 'btn small',
    onAction: async () => {
      const alertEl = ensureOrderActionModalAlert();
      const feeRaw = raiseFeeInput ? raiseFeeInput.value.trim() : '';
      const feeVal = Number(feeRaw);

      if (feeRaw === '' || !Number.isFinite(feeVal) || feeVal <= 0) {
        if (alertEl) {
          alertEl.textContent = 'Delivery fee must be a valid amount.';
          alertEl.classList.remove('hidden');
        }
        if (raiseFeeInput) raiseFeeInput.focus();
        return false;
      }

      try {
        const resp = await fetch(`${API_BASE_URL}/orders/${orderId}/delivery-fee`, {
          method: 'POST',
          headers: getAuthHeaders(),
          body: JSON.stringify({ delivery_fee_pkr: feeVal })
        });
        const resData = await resp.json().catch(() => null);

        if (resp.ok && resData && resData.success && resData.data) {
          const updated = resData.data;
          if (updated.remaining_wallet_balance_pkr !== undefined) {
            if (currentUser) {
              currentUser.wallet_balance_pkr = updated.remaining_wallet_balance_pkr;
              sessionStorage.setItem('agrigrid_user', JSON.stringify(currentUser));
            }
            if (headerWalletBalance) {
              headerWalletBalance.textContent = formatTotalRs(updated.remaining_wallet_balance_pkr);
            }
          }
          showToast(`Delivery fee updated to ${formatFeeRs(updated.delivery_fee_pkr)}.`, 'success');
          fetchBuyerOrders(currentBuyerOrdersPage);
          return true;
        }

        const errMsg = resData?.error || resData?.message || 'Failed to update delivery fee.';
        if (alertEl) {
          alertEl.textContent = errMsg;
          alertEl.classList.remove('hidden');
        }
        showToast(errMsg, 'error');
        return false;
      } catch (err) {
        console.error('Raise delivery fee error:', err);
        const netMsg = 'Network error while updating delivery fee.';
        if (alertEl) {
          alertEl.textContent = netMsg;
          alertEl.classList.remove('hidden');
        }
        showToast(netMsg, 'error');
        return false;
      }
    }
  });

  const openedSeq = activeModalSeq;
  if (raiseFeeInfoText) {
    raiseFeeInfoText.textContent = `Current fee: ${currentFeeLabel} · Minimum for this delivery: Loading…`;
  }
  if (raiseFeeInput) {
    raiseFeeInput.value = '';
  }

  if (order.listing_id) {
    try {
      const qResp = await fetch(`${API_BASE_URL}/orders/delivery-fee-quote`, {
        method: 'POST',
        headers: getAuthHeaders(),
        body: JSON.stringify({ listing_id: Number(order.listing_id) })
      });
      const qData = await qResp.json().catch(() => null);
      if (openedSeq !== activeModalSeq || !orderActionModal || orderActionModal.classList.contains('hidden')) return;

      if (qResp.ok && qData && qData.success && qData.data) {
        const q = qData.data;
        const floorText = formatTotalRs(q.floor_fee_pkr);
        const basisNote = (q.floor_basis === 'distance' && q.distance_km !== null && q.distance_km !== undefined)
          ? `${floorText} (${q.distance_km} km)`
          : `${floorText} (flat minimum — no warehouse location on file)`;

        if (raiseFeeInfoText) {
          raiseFeeInfoText.textContent = `Current fee: ${currentFeeLabel} · Minimum for this delivery: ${basisNote}`;
        }
        if (raiseFeeInput) {
          raiseFeeInput.min = String(q.floor_fee_pkr);
          if (!hasFee && !raiseFeeInput.value) {
            raiseFeeInput.value = String(q.floor_fee_pkr);
          }
        }
      } else if (raiseFeeInfoText) {
        raiseFeeInfoText.textContent = `Current fee: ${currentFeeLabel}`;
      }
    } catch (e) {
      if (openedSeq === activeModalSeq && raiseFeeInfoText) {
        raiseFeeInfoText.textContent = `Current fee: ${currentFeeLabel}`;
      }
    }
  } else if (raiseFeeInfoText) {
    raiseFeeInfoText.textContent = `Current fee: ${currentFeeLabel}`;
  }
}

window.handleBuyerCancelOrder = function(orderId, orderNumber) {
  openBuyerOrderActionModal({
    title: 'Cancel Order',
    message: `Are you sure you want to cancel order ${orderNumber}? Escrow funds will be refunded to your wallet.`,
    confirmLabel: 'Cancel Order',
    confirmClass: 'btn-danger',
    onAction: async () => {
      try {
        const resp = await fetch(`${API_BASE_URL}/orders/${orderId}/cancel`, {
          method: 'POST',
          headers: getAuthHeaders()
        });
        const resData = await resp.json().catch(() => null);
        if (resp.ok && resData && resData.success) {
          const refunded = (resData.data?.refunded_amount_pkr || 0) + (resData.data?.delivery_fee_pkr || 0);
          if (currentUser) {
            currentUser.wallet_balance_pkr = (currentUser.wallet_balance_pkr || 0) + refunded;
            sessionStorage.setItem('agrigrid_user', JSON.stringify(currentUser));
          }
          if (headerWalletBalance) {
            const cur = currentUser ? currentUser.wallet_balance_pkr : (parseFloat(headerWalletBalance.textContent.replace(/[^\d.]/g, '')) || 0);
            headerWalletBalance.textContent = formatTotalRs(cur);
          }
          showToast(resData.message || 'Order cancelled successfully. Funds refunded and crop restored to catalog.', 'success');
          fetchBuyerOrders(currentBuyerOrdersPage);
        } else {
          const err = resData?.error || resData?.message || 'Failed to cancel order.';
          showToast(err, 'error');
          fetchBuyerOrders(currentBuyerOrdersPage);
        }
      } catch (e) {
        console.error('Cancel order error:', e);
        showToast('Network error while cancelling order.', 'error');
        fetchBuyerOrders(currentBuyerOrdersPage);
      }
    }
  });
};

window.handleBuyerDisputeOrder = function(orderId, orderNumber) {
  openBuyerOrderActionModal({
    title: 'Flag Order Dispute',
    message: `Are you sure you want to flag a formal dispute on order ${orderNumber}? Escrow funds will be frozen.`,
    confirmLabel: 'Submit Dispute',
    confirmClass: 'btn small',
    onAction: async () => {
      try {
        const resp = await fetch(`${API_BASE_URL}/orders/${orderId}/dispute`, {
          method: 'POST',
          headers: getAuthHeaders()
        });
        const resData = await resp.json().catch(() => null);
        if (resp.ok && resData && resData.success) {
          showToast(resData.message || 'Dispute registered. Escrow funds have been frozen.', 'success');
          fetchBuyerOrders(currentBuyerOrdersPage);
        } else {
          const err = resData?.error || resData?.message || 'Failed to dispute order.';
          showToast(err, 'error');
          fetchBuyerOrders(currentBuyerOrdersPage);
        }
      } catch (e) {
        console.error('Dispute order error:', e);
        showToast('Network error while disputing order.', 'error');
        fetchBuyerOrders(currentBuyerOrdersPage);
      }
    }
  });
};

const FILTER_STATUS_LABELS = {
  '': 'All',
  Escrow_Funded: 'Escrow Funded',
  In_Transit: 'In Transit',
  Delivered: 'Delivered',
  Completed: 'Completed',
  Cancelled: 'Cancelled',
  Disputed: 'Disputed'
};

// Initialization
document.addEventListener('DOMContentLoaded', () => {
  initHeaderProfile();
  if (buyerOrdersPaginationInfo) buyerOrdersPaginationInfo.textContent = 'No orders to show';
  buyerChips.forEach(chip => {
    if (chip) {
      const val = chip.getAttribute('data-status') || '';
      if (Object.prototype.hasOwnProperty.call(FILTER_STATUS_LABELS, val)) {
        chip.textContent = FILTER_STATUS_LABELS[val];
      }
    }
  });
  fetchBuyerOrders(1);

  if (closeOrderActionModalBtn) {
    closeOrderActionModalBtn.addEventListener('click', closeBuyerOrderActionModal);
  }
  if (cancelOrderActionBtn) {
    cancelOrderActionBtn.addEventListener('click', closeBuyerOrderActionModal);
  }
  if (confirmOrderActionBtn) {
    confirmOrderActionBtn.addEventListener('click', submitBuyerOrderActionModal);
  }
  if (orderActionModal) {
    orderActionModal.addEventListener('click', (e) => {
      if (e.target === orderActionModal) closeBuyerOrderActionModal();
    });
  }
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && orderActionModal && !orderActionModal.classList.contains('hidden')) {
      closeBuyerOrderActionModal();
    }
  });

  // Status Filter Chips for Buyer Orders
  buyerChips.forEach(chip => {
    if (chip) {
      chip.addEventListener('click', () => {
        buyerChips.forEach(c => c && c.classList.remove('active'));
        chip.classList.add('active');
        currentBuyerOrdersStatus = chip.getAttribute('data-status') || '';
        fetchBuyerOrders(1);
      });
    }
  });

  // Pagination for Buyer Orders
  if (buyerOrdersPrevBtn) {
    buyerOrdersPrevBtn.addEventListener('click', () => {
      if (currentBuyerOrdersPage > 1) fetchBuyerOrders(currentBuyerOrdersPage - 1);
    });
  }

  if (buyerOrdersNextBtn) {
    buyerOrdersNextBtn.addEventListener('click', () => {
      if (currentBuyerOrdersPage < totalBuyerOrdersPages) fetchBuyerOrders(currentBuyerOrdersPage + 1);
    });
  }
});
