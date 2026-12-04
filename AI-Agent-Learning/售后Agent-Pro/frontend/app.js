/* 安心购 · 售后助手前端逻辑：SSE 流式对话 + 实时订单侧栏 */

const $ = (selector) => document.querySelector(selector);

const state = {
  sessionId: localStorage.getItem('after_sales_session') || '',
  orders: [],
  streaming: false,
  abortController: null,
  lastEventId: 0,
  eventSource: null,
  reconnectTimer: null,
  flashIds: new Set(),
};

const STATUS_BADGE = {
  created: 'created',
  paid: 'paid',
  shipped: 'shipped',
  completed: 'completed',
  cancelled: 'cancelled',
  pending: 'pending',
  approved: 'approved',
  rejected: 'rejected',
};

/* ------------------------------------------------------------ 工具函数 */
function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function formatInline(text) {
  return text.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
}

function renderText(text) {
  const lines = escapeHtml(text).split(/\n+/);
  let html = '';
  let inList = false;
  for (const raw of lines) {
    const line = raw.trim();
    if (!line) continue;
    if (/^[-•]\s+/.test(line)) {
      if (!inList) {
        html += '<ul>';
        inList = true;
      }
      html += `<li>${formatInline(line.replace(/^[-•]\s+/, ''))}</li>`;
    } else {
      if (inList) {
        html += '</ul>';
        inList = false;
      }
      html += `<p>${formatInline(line)}</p>`;
    }
  }
  if (inList) html += '</ul>';
  return html || '<p></p>';
}

function nowTime() {
  const date = new Date();
  return `${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`;
}

function badge(status, text) {
  const cls = STATUS_BADGE[status] || 'created';
  return `<span class="badge ${cls}">${escapeHtml(text || status)}</span>`;
}

function toast(message, kind = '') {
  const stack = $('#toastStack');
  const node = document.createElement('div');
  node.className = 'toast';
  node.innerHTML = `<span class="dot online"></span><span>${escapeHtml(message)}</span>`;
  if (kind === 'error') {
    node.style.borderLeftColor = 'var(--red)';
    node.querySelector('.dot').className = 'dot offline';
  }
  stack.appendChild(node);
  setTimeout(() => {
    node.classList.add('out');
    setTimeout(() => node.remove(), 260);
  }, 4200);
}

async function fetchJSON(url, options) {
  const response = await fetch(url, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error || `请求失败（${response.status}）`);
  }
  return data;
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
    text.textContent = '正在连接实时数据…';
  } else {
    dot.classList.add('offline');
    text.textContent = '连接中断，正在重连…';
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
    if (data.id) {
      state.lastEventId = Math.max(state.lastEventId, data.id);
    }
    handleRealtimeEvent(data);
  };

  ['ready', 'order_created', 'order_updated', 'refund_created', 'refund_updated', 'orders_seeded'].forEach(
    (name) => source.addEventListener(name, handle)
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

function handleRealtimeEvent(data) {
  if (data.type === 'ready') return;

  const order = data.payload && (data.payload.order || data.payload.refund);
  if (order && order.order_id) {
    state.flashIds.add(order.order_id);
  }

  if (data.type === 'order_updated' && data.payload.order) {
    const item = data.payload.order;
    toast(`订单 #${item.order_id} 状态更新为「${item.status_text}」`);
  } else if (data.type === 'order_created' && data.payload.order) {
    const item = data.payload.order;
    toast(`新订单 #${item.order_id} 已创建 · ¥${item.amount}`);
  } else if (data.type === 'refund_updated' && data.payload.refund) {
    const item = data.payload.refund;
    toast(`订单 #${item.order_id} 退款申请${item.status_text}`);
  } else if (data.type === 'refund_created' && data.payload.refund) {
    const item = data.payload.refund;
    toast(`订单 #${item.order_id} 收到新的退款申请`);
  }

  clearTimeout(handleRealtimeEvent.timer);
  handleRealtimeEvent.timer = setTimeout(() => loadOrders({ silent: true }), 180);
}

/* ------------------------------------------------------------ 订单侧栏 */
async function loadOrders(options = {}) {
  const keyword = $('#orderSearch').value.trim();
  try {
    const data = await fetchJSON(`/api/orders?keyword=${encodeURIComponent(keyword)}&limit=60`);
    state.orders = data.orders || [];
    renderOrders();
  } catch (error) {
    if (!options.silent) toast(error.message, 'error');
    if (!state.orders.length) {
      $('#orderList').innerHTML = '<div class="order-empty">订单加载失败，请点击 ↻ 重试</div>';
    }
  }
}

function renderOrders() {
  const list = $('#orderList');
  if (!state.orders.length) {
    list.innerHTML = '<div class="order-empty">没有找到订单</div>';
    return;
  }

  list.innerHTML = state.orders
    .map((order) => {
      const flash = state.flashIds.has(order.order_id) ? ' flash' : '';
      return `
        <button class="order-item${flash}" data-order-id="${escapeHtml(order.order_id)}">
          <div class="order-top">
            <span class="order-id">#${escapeHtml(order.order_id)}</span>
            ${badge(order.status, order.status_text)}
          </div>
          <div class="order-meta">
            <span>${escapeHtml(order.user_name || '匿名客户')}</span>
            <span>¥${Number(order.amount).toFixed(2)}</span>
          </div>
          <div class="order-time">更新于 ${escapeHtml((order.updated_at || '').slice(11))}</div>
        </button>`;
    })
    .join('');

  state.flashIds.clear();
  setTimeout(() => {
    document.querySelectorAll('.order-item.flash').forEach((node) => node.classList.remove('flash'));
  }, 1900);
}

/* ------------------------------------------------------------ 消息渲染 */
function hideWelcome() {
  const welcome = $('#welcome');
  if (welcome) welcome.style.display = 'none';
}

function appendUserMessage(text) {
  const node = document.createElement('div');
  node.className = 'msg user';
  node.innerHTML = `
    <div class="msg-body">
      <div class="bubble user">${renderText(text)}</div>
      <div class="msg-time">${nowTime()}</div>
    </div>`;
  $('#messages').appendChild(node);
  scrollToBottom();
}

function createBotMessage() {
  const node = document.createElement('div');
  node.className = 'msg bot';
  node.innerHTML = `
    <div class="msg-avatar">安</div>
    <div class="msg-body">
      <div class="bubble bot">
        <div class="typing-row">
          <span class="typing"><i></i><i></i><i></i></span>
          <span class="typing-label">正在思考…</span>
        </div>
      </div>
      <div class="msg-time">${nowTime()}</div>
    </div>`;
  $('#messages').appendChild(node);
  scrollToBottom();
  return node;
}

function getBubble(node) {
  return node.querySelector('.bubble.bot');
}

function clearTyping(bubble) {
  const typing = bubble.querySelector('.typing-row');
  if (typing) typing.remove();
}

function ensureTrace(bubble) {
  let trace = bubble.querySelector('.tool-trace');
  if (!trace) {
    trace = document.createElement('div');
    trace.className = 'tool-trace';
    bubble.appendChild(trace);
  }
  return trace;
}

function addToolStep(bubble, data) {
  clearTyping(bubble);
  const trace = ensureTrace(bubble);
  const step = document.createElement('div');
  step.className = 'tool-step running';
  step.dataset.tool = data.tool || '';
  step.innerHTML = `
    <span class="spinner"></span>
    <span class="tool-label">${escapeHtml(data.label || data.tool || '执行中')}</span>
    <span class="tool-detail">${escapeHtml(describeArgs(data))}</span>`;
  trace.appendChild(step);
  scrollToBottom();
  return step;
}

function describeArgs(data) {
  const args = data.args || {};
  if (args.order_id) return `订单 ${args.order_id}`;
  if (args.question) return String(args.question).slice(0, 20);
  return '';
}

function finishToolStep(bubble, data) {
  const steps = bubble.querySelectorAll('.tool-step.running');
  let step = null;
  steps.forEach((node) => {
    if (!step && node.dataset.tool === data.tool) step = node;
  });
  if (!step && steps.length) step = steps[steps.length - 1];
  if (!step) return;

  step.classList.remove('running');
  if (!data.ok) step.classList.add('failed');
  step.querySelector('.spinner')?.remove();

  const icon = document.createElement('span');
  icon.className = data.ok ? 'check' : 'cross';
  icon.textContent = data.ok ? '✓' : '!';
  step.prepend(icon);

  const result = document.createElement('span');
  result.className = 'tool-result';
  result.textContent = data.summary || '';
  result.title = data.summary || '';
  step.appendChild(result);

  const strip = $('#toolStrip');
  strip.textContent = data.summary || '';
  scrollToBottom();
}

function appendOrderCard(bubble, order) {
  const card = document.createElement('div');
  card.className = 'result-card';
  card.innerHTML = `
    <div class="result-head">
      <span>订单详情</span>
      ${badge(order.status, order.status_text)}
    </div>
    <div class="result-row"><span>订单号</span><b>#${escapeHtml(order.order_id)}</b></div>
    <div class="result-row"><span>客户</span><b>${escapeHtml(order.user_name || '匿名客户')}</b></div>
    <div class="result-row"><span>订单金额</span><b>¥${Number(order.amount).toFixed(2)}</b></div>
    <div class="result-row"><span>更新时间</span><b>${escapeHtml(order.updated_at || '')}</b></div>`;
  bubble.appendChild(card);
  scrollToBottom();
}

function appendRefundCard(bubble, refund) {
  const card = document.createElement('div');
  card.className = 'result-card';
  card.innerHTML = `
    <div class="result-head">
      <span>退款申请</span>
      ${badge(refund.status, refund.status_text)}
    </div>
    <div class="result-row"><span>订单号</span><b>#${escapeHtml(refund.order_id)}</b></div>
    <div class="result-row"><span>退款原因</span><b>${escapeHtml(refund.reason || '-')}</b></div>
    <div class="result-row"><span>申请编号</span><b>#${escapeHtml(refund.id)}</b></div>
    <div class="result-row"><span>提交时间</span><b>${escapeHtml(refund.created_at || '')}</b></div>`;
  bubble.appendChild(card);
  scrollToBottom();
}

function showAnswer(bubble, text) {
  clearTyping(bubble);
  const content = document.createElement('div');
  content.className = 'answer-content';
  content.innerHTML = renderText(text);
  bubble.appendChild(content);
  scrollToBottom();
}

function showError(bubble, message) {
  clearTyping(bubble);
  const content = document.createElement('div');
  content.className = 'answer-content';
  content.innerHTML = `<p style="color: var(--red)">${escapeHtml(message)}</p>`;
  bubble.appendChild(content);
  scrollToBottom();
}

function scrollToBottom() {
  const box = $('#messages');
  box.scrollTop = box.scrollHeight;
}

/* ------------------------------------------------------------ 聊天 */
function readSSEBuffer(buffer, onEvent) {
  let index;
  while ((index = buffer.indexOf('\n\n')) >= 0) {
    const chunk = buffer.slice(0, index);
    buffer = buffer.slice(index + 2);

    let event = 'message';
    const dataLines = [];
    for (const line of chunk.split('\n')) {
      if (line.startsWith(':')) continue;
      if (line.startsWith('event:')) event = line.slice(6).trim();
      else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim());
    }
    if (!dataLines.length) continue;
    try {
      onEvent(event, JSON.parse(dataLines.join('')));
    } catch {
      /* 忽略无法解析的片段 */
    }
  }
  return buffer;
}

async function streamChat(message) {
  const controller = new AbortController();
  state.abortController = controller;
  state.streaming = true;
  $('#send').disabled = true;
  const strip = $('#toolStrip');
  strip.classList.remove('hidden');
  strip.textContent = '小安正在处理…';

  const botNode = createBotMessage();
  const bubble = getBubble(botNode);
  let answered = false;

  try {
    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: state.sessionId, message }),
      signal: controller.signal,
    });

    if (!response.ok || !response.body) {
      const errorText = await response.text().catch(() => '');
      throw new Error(errorText || `服务返回 ${response.status}`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      buffer = readSSEBuffer(buffer, (event, data) => {
        if (data.type === 'session') {
          state.sessionId = data.session_id;
          localStorage.setItem('after_sales_session', data.session_id);
        } else if (data.type === 'status') {
          const label = bubble.querySelector('.typing-label');
          if (label) label.textContent = data.message || '正在思考…';
        } else if (data.type === 'tool_start') {
          addToolStep(bubble, data);
          strip.textContent = `正在${data.label || '执行工具'}…`;
        } else if (data.type === 'tool_end') {
          finishToolStep(bubble, data);
          const result = data.result || {};
          if (data.tool === 'search_order' && data.ok && result.order) {
            appendOrderCard(bubble, result.order);
          } else if (data.tool === 'create_refund' && data.ok && result.refund) {
            appendRefundCard(bubble, result.refund);
          } else if (data.tool === 'get_refund_status' && data.ok && result.has_request) {
            appendRefundCard(bubble, result.refund);
          }
        } else if (data.type === 'answer') {
          answered = true;
          showAnswer(bubble, data.content || '');
        } else if (data.type === 'error') {
          answered = true;
          showError(bubble, data.message || '处理失败，请稍后重试。');
        }
      });
    }
    if (buffer.trim()) {
      readSSEBuffer(`${buffer}\n\n`, () => {});
    }
    if (!answered) {
      showError(bubble, '没有收到完整回答，请重试。');
    }
  } catch (error) {
    if (error.name === 'AbortError') {
      showError(bubble, '本次对话已取消。');
    } else {
      showError(bubble, `网络异常：${error.message}`);
    }
  } finally {
    state.streaming = false;
    state.abortController = null;
    $('#send').disabled = false;
    strip.classList.add('hidden');
    strip.textContent = '';
    loadOrders({ silent: true });
    $('#input').focus();
  }
}

function sendMessage(text) {
  const message = String(text || '').trim();
  if (!message || state.streaming) return;

  hideWelcome();
  appendUserMessage(message);
  const input = $('#input');
  input.value = '';
  input.style.height = 'auto';
  streamChat(message);
}

/* ------------------------------------------------------------ 事件绑定 */
function bindEvents() {
  const composer = $('#composer');
  const input = $('#input');

  composer.addEventListener('submit', (event) => {
    event.preventDefault();
    sendMessage(input.value);
  });

  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      sendMessage(input.value);
    }
  });

  input.addEventListener('input', () => {
    input.style.height = 'auto';
    input.style.height = `${Math.min(input.scrollHeight, 140)}px`;
  });

  $('#messages').addEventListener('click', (event) => {
    const quick = event.target.closest('.quick-card');
    if (quick) {
      sendMessage(quick.dataset.question || quick.textContent);
    }
  });

  $('#orderList').addEventListener('click', (event) => {
    const item = event.target.closest('.order-item');
    if (!item) return;
    const orderId = item.dataset.orderId;
    input.value = `帮我查一下订单 ${orderId} 现在是什么状态`;
    input.focus();
    input.dispatchEvent(new Event('input'));
    if (window.innerWidth <= 760) closeSidebar();
  });

  let searchTimer = null;
  $('#orderSearch').addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => loadOrders(), 260);
  });

  $('#refreshOrders').addEventListener('click', async () => {
    await loadOrders();
    toast('订单列表已刷新');
  });

  $('#newChat').addEventListener('click', () => {
    if (state.abortController) state.abortController.abort();
    state.sessionId = crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}`;
    localStorage.setItem('after_sales_session', state.sessionId);
    const welcome = $('#welcome');
    if (welcome) welcome.style.display = '';
    document.querySelectorAll('.msg').forEach((node) => node.remove());
    $('#orderSearch').value = '';
    loadOrders({ silent: true });
    input.focus();
  });

  $('#openSidebar').addEventListener('click', openSidebar);
  $('#closeSidebar').addEventListener('click', closeSidebar);
  $('#sidebarMask').addEventListener('click', closeSidebar);

  window.addEventListener('beforeunload', () => {
    if (state.eventSource) state.eventSource.close();
  });
}

function openSidebar() {
  $('#sidebar').classList.add('open');
  $('#sidebarMask').classList.add('show');
}

function closeSidebar() {
  $('#sidebar').classList.remove('open');
  $('#sidebarMask').classList.remove('show');
}

/* ------------------------------------------------------------ 启动 */
async function init() {
  bindEvents();

  try {
    const data = await fetchJSON('/api/stats');
    state.lastEventId = (data.stats && data.stats.latest_event_id) || 0;
  } catch {
    /* 忽略，事件流会从 0 开始补发 */
  }

  await loadOrders({ silent: true });
  connectEvents();
  $('#input').focus();
}

document.addEventListener('DOMContentLoaded', init);
