/* 售后运营控制台：订单管理、退款审核、模拟器与实时事件流 */

const $ = (selector) => document.querySelector(selector);

const STATUS_TEXT = {
  created: '已创建',
  paid: '已支付',
  shipped: '已发货',
  completed: '已完成',
  cancelled: '已取消',
  pending: '待审核',
  approved: '已通过',
  rejected: '已拒绝',
};

const EVENT_LABEL = {
  order_created: '新订单',
  order_updated: '状态更新',
  refund_created: '新退款',
  refund_updated: '退款审核',
  orders_seeded: '初始化',
  ready: '连接',
};

const state = {
  lastEventId: 0,
  eventSource: null,
  reconnectTimer: null,
  eventCount: 0,
  refreshTimer: null,
  orders: [],
  refunds: [],
};

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function badge(status) {
  const cls = ['paid', 'shipped', 'completed', 'cancelled', 'created', 'pending', 'approved', 'rejected'].includes(status)
    ? status
    : 'created';
  return `<span class="badge ${cls}">${escapeHtml(STATUS_TEXT[status] || status)}</span>`;
}

function toast(message, kind = '') {
  const node = document.createElement('div');
  node.className = 'toast';
  node.innerHTML = `<span class="dot online"></span><span>${escapeHtml(message)}</span>`;
  if (kind === 'error') {
    node.style.borderLeftColor = 'var(--red)';
    node.querySelector('.dot').className = 'dot offline';
  }
  $('#toastStack').appendChild(node);
  setTimeout(() => {
    node.classList.add('out');
    setTimeout(() => node.remove(), 260);
  }, 3800);
}

async function fetchJSON(url, options) {
  const response = await fetch(url, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `请求失败（${response.status}）`);
  return data;
}

/* ------------------------------------------------------------ 数据加载 */
async function loadStats() {
  try {
    const data = await fetchJSON('/api/stats');
    const stats = data.stats || {};
    $('#statTotal').textContent = stats.total_orders ?? '-';
    $('#statAmount').textContent = `¥${Number(stats.active_amount || 0).toLocaleString('zh-CN', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })}`;
    $('#statRefunds').textContent = stats.pending_refunds ?? '-';
    $('#statToday').textContent = stats.today_orders ?? '-';
    const sim = $('#statSim');
    sim.textContent = stats.simulator_running ? '运行中' : '已停止';
    sim.style.color = stats.simulator_running ? 'var(--green)' : 'var(--red)';
    if (stats.latest_event_id) {
      state.lastEventId = Math.max(state.lastEventId, stats.latest_event_id);
    }
  } catch (error) {
    toast(error.message, 'error');
  }
}

async function loadOrders() {
  if (document.activeElement && document.activeElement.closest('#orderRows') && document.activeElement.tagName === 'SELECT') {
    return;
  }
  const keyword = $('#orderSearch').value.trim();
  const status = $('#statusFilter').value;
  try {
    const data = await fetchJSON(
      `/api/orders?keyword=${encodeURIComponent(keyword)}&status=${encodeURIComponent(status)}&limit=100`
    );
    state.orders = data.orders || [];
    renderOrders();
  } catch (error) {
    toast(error.message, 'error');
  }
}

async function loadRefunds() {
  try {
    const data = await fetchJSON('/api/refunds?limit=100');
    state.refunds = data.refunds || [];
    renderRefunds();
  } catch (error) {
    toast(error.message, 'error');
  }
}

async function loadRecentEvents() {
  const after = Math.max(0, state.lastEventId - 60);
  try {
    const data = await fetchJSON(`/api/events?after_id=${after}&limit=100`);
    (data.events || []).slice(-20).forEach((event) => appendEvent(event, true));
  } catch {
    /* 事件接口失败不影响主流程 */
  }
}

/* ------------------------------------------------------------ 渲染 */
function renderOrders() {
  const body = $('#orderRows');
  if (!state.orders.length) {
    body.innerHTML = '<tr><td colspan="5" class="sub" style="padding:24px;text-align:center">没有符合条件的订单</td></tr>';
    return;
  }

  body.innerHTML = state.orders
    .map(
      (order) => `
      <tr data-order-id="${escapeHtml(order.order_id)}">
        <td>
          <b>#${escapeHtml(order.order_id)}</b>
          <div class="sub">${escapeHtml(order.user_name || '匿名客户')}</div>
        </td>
        <td class="num">¥${Number(order.amount).toFixed(2)}</td>
        <td>${badge(order.status)}</td>
        <td class="sub">${escapeHtml((order.updated_at || '').slice(5))}</td>
        <td>
          <div class="btn-row">
            <select data-role="status">
              ${['created', 'paid', 'shipped', 'completed', 'cancelled']
                .map(
                  (status) =>
                    `<option value="${status}" ${status === order.status ? 'selected' : ''}>${STATUS_TEXT[status]}</option>`
                )
                .join('')}
            </select>
            <button class="btn" data-action="save">保存</button>
            <button class="btn" data-action="advance" ${
              ['created', 'paid', 'shipped'].includes(order.status) ? '' : 'disabled style="opacity:.45"'
            }>推进</button>
          </div>
        </td>
      </tr>`
    )
    .join('');
}

function renderRefunds() {
  const box = $('#refundList');
  if (!state.refunds.length) {
    box.innerHTML = '<p class="hint">暂无退款申请</p>';
    return;
  }

  const sorted = [...state.refunds].sort((a, b) => {
    if (a.status === 'pending' && b.status !== 'pending') return -1;
    if (b.status === 'pending' && a.status !== 'pending') return 1;
    return b.id - a.id;
  });

  box.innerHTML = sorted
    .map(
      (refund) => `
      <div class="refund-item" data-refund-id="${refund.id}">
        <div class="refund-top">
          <span>订单 #${escapeHtml(refund.order_id)}</span>
          ${badge(refund.status)}
        </div>
        <p class="refund-reason">原因：${escapeHtml(refund.reason || '-')}</p>
        <div class="refund-meta">
          <span>申请 #${escapeHtml(refund.id)}</span>
          <span>${escapeHtml((refund.created_at || '').slice(5))}</span>
        </div>
        ${
          refund.status === 'pending'
            ? `<div class="btn-row">
                 <button class="btn btn-success" data-action="approve">通过</button>
                 <button class="btn btn-danger" data-action="reject">拒绝</button>
               </div>`
            : ''
        }
      </div>`
    )
    .join('');
}

function describeEvent(event) {
  const payload = event.payload || {};
  const order = payload.order || {};
  const refund = payload.refund || {};
  switch (event.type) {
    case 'order_created':
      return `#${order.order_id} 新订单 · ¥${Number(order.amount || 0).toFixed(2)}`;
    case 'order_updated':
      return `#${order.order_id} → ${STATUS_TEXT[order.status] || order.status}`;
    case 'refund_created':
      return `#${refund.order_id} 提交退款申请`;
    case 'refund_updated':
      return `#${refund.order_id} 退款${STATUS_TEXT[refund.status] || refund.status}`;
    case 'orders_seeded':
      return `写入 ${payload.count || 0} 笔示例订单`;
    default:
      return event.type;
  }
}

function appendEvent(event, prepend = true) {
  const log = $('#eventLog');
  const empty = log.querySelector('.hint');
  if (empty) empty.remove();

  const row = document.createElement('div');
  row.className = 'event-row';
  row.innerHTML = `
    <time>${escapeHtml((event.created_at || '').slice(11))}</time>
    <span class="ev-type">${escapeHtml(EVENT_LABEL[event.type] || event.type)}</span>
    <span>${escapeHtml(describeEvent(event))}</span>`;

  if (prepend) {
    log.prepend(row);
    while (log.children.length > 60) log.lastElementChild.remove();
  } else {
    log.appendChild(row);
  }
  state.eventCount += 1;
  $('#eventCount').textContent = `${state.eventCount} 条`;
}

/* ------------------------------------------------------------ 实时连接 */
function setLive(status) {
  const dot = $('#liveDot');
  const text = $('#liveText');
  dot.className = 'dot';
  if (status === 'online') {
    dot.classList.add('online');
    text.textContent = '实时数据已连接';
  } else if (status === 'connecting') {
    dot.classList.add('connecting');
    text.textContent = '正在连接…';
  } else {
    dot.classList.add('offline');
    text.textContent = '连接中断，重连中…';
  }
}

function connectEvents() {
  if (state.eventSource) {
    state.eventSource.close();
    state.eventSource = null;
  }
  setLive('connecting');

  const source = new EventSource(`/api/events/stream?last_id=${state.lastEventId}`);
  state.eventSource = source;

  const handle = (event) => {
    let data;
    try {
      data = JSON.parse(event.data);
    } catch {
      return;
    }
    if (data.type === 'ready') return;
    if (data.id) state.lastEventId = Math.max(state.lastEventId, data.id);

    appendEvent(data);
    if (data.type !== 'orders_seeded') {
      toast(describeEvent(data));
    }
    scheduleRefresh();
  };

  ['order_created', 'order_updated', 'refund_created', 'refund_updated', 'orders_seeded'].forEach((name) =>
    source.addEventListener(name, handle)
  );

  source.onopen = () => {
    setLive('online');
    if (state.reconnectTimer) {
      clearTimeout(state.reconnectTimer);
      state.reconnectTimer = null;
    }
  };

  source.onerror = () => {
    setLive('offline');
    source.close();
    state.eventSource = null;
    if (!state.reconnectTimer) {
      state.reconnectTimer = setTimeout(() => {
        state.reconnectTimer = null;
        connectEvents();
      }, 2500);
    }
  };
}

function scheduleRefresh() {
  clearTimeout(state.refreshTimer);
  state.refreshTimer = setTimeout(() => {
    loadStats();
    loadOrders();
    loadRefunds();
  }, 250);
}

/* ------------------------------------------------------------ 操作 */
async function updateOrderStatus(orderId, status) {
  await fetchJSON(`/api/admin/orders/${encodeURIComponent(orderId)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status }),
  });
  toast(`订单 #${orderId} 已更新为「${STATUS_TEXT[status] || status}」`);
}

async function advanceOrder(orderId) {
  await fetchJSON(`/api/admin/orders/${encodeURIComponent(orderId)}/advance`, { method: 'POST' });
}

async function decideRefund(refundId, status) {
  await fetchJSON(`/api/admin/refunds/${refundId}/decide`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status }),
  });
  toast(`退款申请 #${refundId} 已${status === 'approved' ? '通过' : '拒绝'}`);
}

function bindEvents() {
  $('#orderRows').addEventListener('click', async (event) => {
    const button = event.target.closest('button[data-action]');
    if (!button) return;
    const row = button.closest('tr');
    const orderId = row.dataset.orderId;
    button.disabled = true;
    try {
      if (button.dataset.action === 'save') {
        await updateOrderStatus(orderId, row.querySelector('select[data-role="status"]').value);
      } else if (button.dataset.action === 'advance') {
        await advanceOrder(orderId);
      }
      scheduleRefresh();
    } catch (error) {
      toast(error.message, 'error');
    } finally {
      button.disabled = false;
    }
  });

  $('#refundList').addEventListener('click', async (event) => {
    const button = event.target.closest('button[data-action]');
    if (!button) return;
    const item = button.closest('.refund-item');
    const refundId = item.dataset.refundId;
    const status = button.dataset.action === 'approve' ? 'approved' : 'rejected';
    button.disabled = true;
    try {
      await decideRefund(refundId, status);
      scheduleRefresh();
    } catch (error) {
      toast(error.message, 'error');
      button.disabled = false;
    }
  });

  $('#createForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    const amount = Number($('#newAmount').value);
    if (!amount || amount <= 0) {
      toast('请输入有效的订单金额', 'error');
      return;
    }
    try {
      const data = await fetchJSON('/api/admin/orders', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_name: $('#newName').value.trim(),
          amount,
          status: $('#newStatus').value,
        }),
      });
      toast(`订单 #${data.order.order_id} 创建成功`);
      $('#newAmount').value = '';
      $('#newName').value = '';
      scheduleRefresh();
    } catch (error) {
      toast(error.message, 'error');
    }
  });

  $('#simulateBtn').addEventListener('click', async () => {
    const button = $('#simulateBtn');
    button.disabled = true;
    try {
      const data = await fetchJSON('/api/admin/simulate', { method: 'POST' });
      toast(data.count ? `已产生 ${data.count} 条变化` : '本轮没有产生变化');
    } catch (error) {
      toast(error.message, 'error');
    } finally {
      button.disabled = false;
    }
  });

  $('#refreshBtn').addEventListener('click', () => {
    loadOrders();
    loadStats();
  });
  $('#refreshRefunds').addEventListener('click', () => loadRefunds());

  let searchTimer = null;
  $('#orderSearch').addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(loadOrders, 260);
  });
  $('#statusFilter').addEventListener('change', loadOrders);
}

/* ------------------------------------------------------------ 启动 */
async function init() {
  bindEvents();
  await loadStats();
  await Promise.all([loadOrders(), loadRefunds(), loadRecentEvents()]);
  connectEvents();
}

document.addEventListener('DOMContentLoaded', init);
