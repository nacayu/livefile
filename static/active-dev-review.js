(() => {
  'use strict';
  const button = document.getElementById('active-dev-review-open');
  if (!button) return;
  const documentId = document.body.dataset.documentId;
  // Mount prefix published by the template; every request URL is built from it.
  const LIVEFILE_BASE = (function () {
    const meta = document.querySelector('meta[name="livefile-base"]');
    return (meta && meta.getAttribute('content')) || '';
  })();
  const ISSUE_API = LIVEFILE_BASE + '/api/issues/' + encodeURIComponent(documentId);
  const REVIEW_API = LIVEFILE_BASE + '/api/active-dev/review/' + encodeURIComponent(documentId);
  const STORE_KEY = 'active-dev-review-identity';
  const STATUS_LABELS = {
    open: '待处理',
    in_progress: '进行中',
    in_review: '待审核',
    review: '待审核',
    changes_requested: '已退回修改',
    blocked: '阻塞',
    done: '已完成',
    cancelled: '已取消',
  };

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function readIdentity() {
    try { return JSON.parse(sessionStorage.getItem(STORE_KEY) || '{}'); } catch (_) { return {}; }
  }
  function saveIdentity(reviewer, token) {
    try { sessionStorage.setItem(STORE_KEY, JSON.stringify({reviewer, token})); } catch (_) {}
  }

  function createDialog() {
    const dialog = el('dialog', 'active-dev-review-dialog');
    dialog.id = 'active-dev-review-dialog';
    dialog.setAttribute('aria-modal', 'true');
    const form = el('form', 'active-dev-review-form');
    const head = el('header', 'active-dev-review-head');
    head.append(
      el('h2', '', '需求评审'),
      el('p', '', '通过必须填写最终证明；退回必须填写原因。评审记录会追加到需求文件。'),
      el('p', 'active-dev-review-hint', '图片/截图请先放到项目 .agents/evidence/<分类>/，在意见或最终证明里写路径或链接；此表单不支持直接上传图片。')
    );
    const identity = el('div', 'active-dev-review-identity');
    const reviewer = document.createElement('input');
    reviewer.placeholder = '审核人'; reviewer.required = true; reviewer.maxLength = 80;
    const token = document.createElement('input');
    token.placeholder = '写操作 token（服务端未配置可留空）'; token.type = 'password';
    identity.append(reviewer, token);
    const itemRow = el('label', 'active-dev-review-row', '需求');
    const itemSelect = document.createElement('select');
    itemRow.append(itemSelect);
    const status = el('p', 'active-dev-review-status');
    const commentLabel = el('label', 'active-dev-review-row', '意见/退回原因');
    const comment = document.createElement('textarea');
    comment.rows = 4;
    comment.placeholder = '例如：图片区高度仍不对；截图见 ../evidence/<分类>/xxx.png';
    commentLabel.append(comment);
    const proofLabel = el('label', 'active-dev-review-row', '最终证明（通过必填）');
    const proof = document.createElement('textarea');
    proof.rows = 4;
    proof.placeholder = '粘贴验收结论、截图 URL、命令输出或证据路径';
    proofLabel.append(proof);
    const notice = el('div', 'active-dev-review-notice');
    const actions = el('div', 'active-dev-review-actions');
    const approve = el('button', 'approve', '通过并完成');
    const reject = el('button', 'reject', '退回修改');
    const discuss = el('button', 'discuss', '仅记录讨论');
    const cancel = el('button', 'cancel', '取消');
    [cancel, discuss, reject, approve].forEach(buttonNode => { buttonNode.type = 'button'; actions.append(buttonNode); });
    form.append(head, identity, itemRow, status, commentLabel, proofLabel, notice, actions);
    dialog.append(form);
    document.body.append(dialog);

    const stored = readIdentity();
    reviewer.value = stored.reviewer || '';
    token.value = stored.token || '';
    let items = [];
    let selected = null;

    function fillItems() {
      itemSelect.replaceChildren();
      items.forEach(item => {
        const option = document.createElement('option');
        option.value = item.id;
        option.textContent = item.id + ' ' + (item.title || '') + ' · ' + (STATUS_LABELS[item.status] || item.status || 'open');
        itemSelect.append(option);
      });
      selected = items.find(item => item.id === itemSelect.value) || items[0] || null;
      renderStatus();
    }
    function renderStatus() {
      if (!selected) {
        status.textContent = '没有可评审需求。';
        approve.disabled = true;
        reject.disabled = true;
        discuss.disabled = true;
        return;
      }
      const currentStatus = selected.status || 'open';
      const round = selected.review_round || selected.round || '';
      const canApprove = currentStatus === 'in_review';
      // 退回修改 must also work on an already-finished requirement: it
      // reopens the item as changes_requested instead of being a dead button.
      const canReject = currentStatus === 'in_review' || currentStatus === 'done';
      approve.disabled = !canApprove;
      reject.disabled = !canReject;
      discuss.disabled = currentStatus === 'cancelled';
      let hint = ' · 需 agent 提交评审后才能通过/退回';
      if (canApprove) hint = ' · 可验收';
      else if (currentStatus === 'done') hint = ' · 已完成；可退回修改重新打开';
      else if (currentStatus === 'changes_requested') hint = ' · 已退回，等待 agent 重新提交';
      status.textContent = '当前状态：' + (STATUS_LABELS[currentStatus] || currentStatus) +
        (round ? ' · 轮次 R' + round : '') + hint;
    }
    async function loadItems() {
      const response = await fetch(ISSUE_API, {cache: 'no-store'});
      if (!response.ok) throw new Error('读取需求失败：HTTP ' + response.status);
      const data = await response.json();
      items = Array.isArray(data.requirements) ? data.requirements : (Array.isArray(data.items) ? data.items : []);
      fillItems();
      if (!items.length) notice.textContent = '当前文档没有需求条目。';
    }
    itemSelect.addEventListener('change', () => {
      selected = items.find(item => item.id === itemSelect.value) || null;
      notice.textContent = '';
      renderStatus();
    });

    async function submit(action) {
      if (!selected) return;
      if (!reviewer.value.trim()) { notice.textContent = '请填写审核人。'; return; }
      if (action === 'approve' && !proof.value.trim()) { notice.textContent = '通过必须填写最终证明。'; return; }
      if (action === 'reject' && !comment.value.trim()) { notice.textContent = '退回必须填写原因。'; return; }
      saveIdentity(reviewer.value.trim(), token.value);
      const response = await fetch(REVIEW_API, {
        method: 'POST',
        headers: {'Content-Type': 'application/json', 'X-Active-Dev-Token': token.value},
        body: JSON.stringify({
          item_id: selected.id,
          action,
          reviewer: reviewer.value.trim(),
          comment: comment.value,
          proof: proof.value,
        }),
      });
      if (!response.ok) {
        let detail = 'HTTP ' + response.status;
        try { detail = (await response.json()).detail || detail; } catch (_) {}
        notice.textContent = '提交失败：' + detail;
        return;
      }
      notice.textContent = action === 'approve' ? '已通过，刷新后生效。' : (action === 'reject' ? '已退回，刷新后生效。' : '讨论已记录。');
      setTimeout(() => window.location.reload(), 600);
    }

    approve.addEventListener('click', () => submit('approve'));
    reject.addEventListener('click', () => submit('reject'));
    discuss.addEventListener('click', () => submit('discuss'));
    cancel.addEventListener('click', () => dialog.close());

    button.addEventListener('click', async () => {
      notice.textContent = '';
      dialog.showModal();
      try { await loadItems(); } catch (error) { notice.textContent = error.message; }
    });
  }

  createDialog();
})();
