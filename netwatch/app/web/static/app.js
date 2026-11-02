'use strict';

const CATEGORIES = ['unknown','pc','laptop','phone','tablet','router','nas','printer','iot','tv','streamer','camera','other'];
const WEEKDAYS = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];

// ── Tab switching ──────────────────────────────────────────────────────────
function switchToTab(name) {
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.toggle('active', p.id === 'panel-' + name));
  if (name === 'dashboard') loadSummary();
  if (name === 'users')     loadUsers();
  if (name === 'schedules') loadSchedules();
  if (name === 'timeline')  loadTimeline();
}
document.querySelectorAll('.tab-btn').forEach(btn => {
  btn.addEventListener('click', () => switchToTab(btn.dataset.tab));
});

// ── Cross-tab navigation ───────────────────────────────────────────────────
function goToDevice(mac) {
  switchToTab('devices');
  requestAnimationFrame(() => {
    const row = document.querySelector(`#devices-tbody tr[data-mac="${mac}"]`);
    if (!row) return;
    row.scrollIntoView({ behavior: 'smooth', block: 'center' });
    row.classList.add('row-highlight');
    setTimeout(() => row.classList.remove('row-highlight'), 2000);
  });
}
function goToEvents(mac) {
  document.getElementById('ev-filter-mac').value = mac;
  _evFilterMac = mac.toLowerCase();
  switchToTab('events');
  renderEvents();
}

// ── Shared state ─────────────────────────────────────────────────────────────
let _devices = [];
let _users = [];
let _sortCol = 'last_seen';
let _sortDir = -1;

function userById(id) { return _users.find(u => u.id === id); }

// ── Dashboard summary ────────────────────────────────────────────────────────
async function loadSummary() {
  try {
    const s = await (await fetch('/api/summary')).json();
    const banner = document.getElementById('summary-banner');
    if (s.learning) {
      banner.style.display = 'block';
      banner.className = 'banner banner-learn';
      banner.textContent = `Learning mode — auto-authorizing devices, blocking nobody until ${fmtDate(s.learning_ends)}.`;
    } else if (!s.blocking_enabled) {
      banner.style.display = 'block';
      banner.className = 'banner banner-info';
      banner.textContent = 'Blocking disabled — monitor only. Enable it in config.yml.';
    } else {
      banner.style.display = 'none';
    }
    const cards = [
      ['Devices', s.devices, ''],
      ['Online', s.online, 'good'],
      ['Blocked', s.blocked, s.blocked ? 'bad' : ''],
      ['Authorized', s.authorized, ''],
      ['Users', s.users, ''],
      ['Users online', s.users_online, 'good'],
      ['Active schedules', s.active_schedules, ''],
    ];
    document.getElementById('summary-cards').innerHTML = cards.map(([label, val, cls]) =>
      `<div class="card stat"><div class="stat-val ${cls}">${val}</div><div class="stat-label">${label}</div></div>`
    ).join('');
  } catch { /* ignore */ }
}

// ── Devices ────────────────────────────────────────────────────────────────
function sortValue(d, col) {
  switch (col) {
    case 'online':        return d.online ? 1 : 0;
    case 'blocked':       return d.blocked ? 1 : 0;
    case 'name':          return (d.name || d.hostname || d.mac).toLowerCase();
    case 'ip':            return (d.ip || '').split('.').map(n => n.padStart(3,'0')).join('.');
    case 'hw_guess':      return (d.hw_guess || '').toLowerCase();
    case 'user_id':       return (userById(d.user_id)?.name || '').toLowerCase();
    case 'last_seen':     return d.last_seen || '';
    case 'notify_online': return d.notify_online ? 1 : 0;
    default:              return (d[col] || '').toString().toLowerCase();
  }
}
function applySort() {
  _devices.sort((a, b) => {
    const av = sortValue(a, _sortCol), bv = sortValue(b, _sortCol);
    if (av < bv) return -_sortDir;
    if (av > bv) return  _sortDir;
    return 0;
  });
}
function updateSortHeaders() {
  document.querySelectorAll('#panel-devices thead th[data-col]').forEach(th => {
    th.classList.remove('sort-asc', 'sort-desc');
    if (th.dataset.col === _sortCol) th.classList.add(_sortDir === 1 ? 'sort-asc' : 'sort-desc');
  });
}
document.querySelectorAll('#panel-devices thead th[data-col]').forEach(th => {
  th.addEventListener('click', () => {
    if (_sortCol === th.dataset.col) { _sortDir *= -1; } else { _sortCol = th.dataset.col; _sortDir = 1; }
    applySort(); updateSortHeaders(); renderDeviceRows();
  });
});

async function loadDevices() {
  const tbody = document.getElementById('devices-tbody');
  try {
    const [dRes, uRes] = await Promise.all([fetch('/api/devices'), fetch('/api/users')]);
    _devices = await dRes.json();
    _users = await uRes.json();
    const online = _devices.filter(d => d.online).length;
    const blocked = _devices.filter(d => d.blocked).length;
    document.getElementById('device-count').textContent =
      `${_devices.length} devices · ${online} online · ${blocked} blocked`;
    if (_devices.length === 0) {
      tbody.innerHTML = '<tr><td colspan="12" class="empty">No devices discovered yet. Click Scan Now.</td></tr>';
      return;
    }
    applySort(); updateSortHeaders(); renderDeviceRows();
  } catch {
    tbody.innerHTML = '<tr><td colspan="12" class="empty">Failed to load devices.</td></tr>';
  }
}
function renderDeviceRows() {
  document.getElementById('devices-tbody').innerHTML = _devices.map(renderDevice).join('');
  attachDeviceHandlers();
}

function accessCell(d) {
  if (d.protected) return `<span class="badge badge-protected">protected</span>`;
  if (d.blocked)   return `<span class="badge badge-blocked" title="${escHtml(d.block_reason||'')}">blocked</span>`;
  return `<span class="badge badge-allowed">allowed</span>`;
}
function renderDevice(d) {
  const dotClass = d.online ? 'dot-online' : 'dot-offline';
  const catOptions = CATEGORIES.map(c => `<option value="${c}" ${c===d.category?'selected':''}>${c}</option>`).join('');
  const userOptions = `<option value="">—</option>` + _users.map(u =>
    `<option value="${u.id}" ${u.id===d.user_id?'selected':''}>${escHtml(u.name)}</option>`).join('');
  const knownClass = d.known ? 'active' : '';
  const shieldClass = d.protected ? 'active' : '';
  const ipCell = d.ip ? `<button class="ip-link" title="Ping ${d.ip}" data-ip="${d.ip}">${d.ip}</button>` : '—';
  const hwos = [d.hw_guess, d.os_guess].filter(x => x && x !== 'unknown').join(' / ') || '—';
  return `
  <tr data-mac="${d.mac}">
    <td><span class="dot ${dotClass}"></span>${d.online ? 'online' : 'offline'}</td>
    <td>
      <div class="name-cell">
        <button class="known-toggle ${knownClass}" title="Authorized (whitelist)" data-mac="${d.mac}" data-known="${d.known}">★</button>
        <button class="shield-toggle ${shieldClass}" title="Protected — never blocked" data-mac="${d.mac}" data-prot="${d.protected}">⛉</button>
        <input class="name-input" data-mac="${d.mac}" value="${escHtml(d.name || d.hostname || '')}" placeholder="${escHtml(d.hostname || d.mac)}" />
      </div>
    </td>
    <td><button class="mac-link" title="Show events" data-mac="${d.mac}">${d.mac}</button></td>
    <td class="ip-text">${ipCell}</td>
    <td>${escHtml(d.vendor || '—')}</td>
    <td title="${d.fp_confidence||0}% confidence">${escHtml(hwos)}</td>
    <td><select class="cat-select" data-mac="${d.mac}">${catOptions}</select></td>
    <td><select class="user-select" data-mac="${d.mac}">${userOptions}</select></td>
    <td>
      ${accessCell(d)}
      <div class="access-btns">
        <button class="btn btn-xs" data-act="allow" data-mac="${d.mac}">allow</button>
        <button class="btn btn-xs" data-act="block" data-mac="${d.mac}">block</button>
        <button class="btn btn-xs" data-act="clear" data-mac="${d.mac}">auto</button>
      </div>
    </td>
    <td class="note-cell"><input class="note-input" data-mac="${d.mac}" maxlength="40" value="${escHtml(d.note || '')}" placeholder="…" /></td>
    <td>${fmtDate(d.last_seen)}</td>
    <td>
      <label title="Alert on power-up"><input type="checkbox" class="chk-online" data-mac="${d.mac}" ${d.notify_online?'checked':''}> up</label>
      <label title="Alert on power-down" style="margin-left:8px"><input type="checkbox" class="chk-offline" data-mac="${d.mac}" ${d.notify_offline?'checked':''}> down</label>
    </td>
  </tr>`;
}

function attachDeviceHandlers() {
  const q = sel => document.querySelectorAll(sel);
  q('.cat-select').forEach(s => s.addEventListener('change', () => patchDevice(s.dataset.mac, { category: s.value })));
  q('.user-select').forEach(s => s.addEventListener('change', () =>
    patchDevice(s.dataset.mac, { user_id: s.value ? parseInt(s.value) : 0 }).then(loadDevices)));
  q('.name-input').forEach(inp => {
    inp.addEventListener('blur', () => patchDevice(inp.dataset.mac, { name: inp.value }));
    inp.addEventListener('keydown', e => { if (e.key === 'Enter') inp.blur(); });
  });
  q('.note-input').forEach(inp => {
    inp.addEventListener('blur', () => patchDevice(inp.dataset.mac, { note: inp.value }));
    inp.addEventListener('keydown', e => { if (e.key === 'Enter') inp.blur(); });
  });
  q('.known-toggle').forEach(btn => btn.addEventListener('click', () => {
    const v = btn.dataset.known !== 'true';
    btn.dataset.known = v; btn.classList.toggle('active', v);
    patchDevice(btn.dataset.mac, { known: v });
  }));
  q('.shield-toggle').forEach(btn => btn.addEventListener('click', () => {
    const v = btn.dataset.prot !== 'true';
    btn.dataset.prot = v; btn.classList.toggle('active', v);
    patchDevice(btn.dataset.mac, { protected: v }).then(loadDevices);
  }));
  q('.chk-online').forEach(c => c.addEventListener('change', () => patchDevice(c.dataset.mac, { notify_online: c.checked })));
  q('.chk-offline').forEach(c => c.addEventListener('change', () => patchDevice(c.dataset.mac, { notify_offline: c.checked })));
  q('#devices-tbody .mac-link').forEach(b => b.addEventListener('click', () => goToEvents(b.dataset.mac)));
  q('#devices-tbody .ip-link').forEach(b => b.addEventListener('click', () => pingIp(b.dataset.ip, b)));
  q('#devices-tbody .access-btns .btn').forEach(b => b.addEventListener('click', () => deviceAccess(b.dataset.mac, b.dataset.act)));
}

async function patchDevice(mac, update) {
  await fetch(`/api/devices/${encodeURIComponent(mac)}`, {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(update),
  });
}

async function deviceAccess(mac, act) {
  if (act === 'clear') {
    const ovs = await (await fetch('/api/overrides')).json();
    await Promise.all(ovs.filter(o => o.kind === 'device' && o.target_id === mac)
      .map(o => fetch(`/api/overrides/${o.id}`, { method: 'DELETE' })));
  } else {
    await fetch('/api/overrides', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind: 'device', target_id: mac, action: act, reason: 'dashboard' }),
    });
  }
  setTimeout(loadDevices, 400);
}

// ── Users ────────────────────────────────────────────────────────────────────
async function loadUsers() {
  try {
    _users = await (await fetch('/api/users')).json();
    const wrap = document.getElementById('users-cards');
    if (_users.length === 0) { wrap.innerHTML = '<div class="empty">No users yet. Add one above.</div>'; return; }
    wrap.innerHTML = _users.map(u => `
      <div class="card user-card" style="border-left:4px solid ${u.color}">
        <div class="user-head">
          <strong>${escHtml(u.name)}</strong>
          <span class="dot ${u.online?'dot-online':'dot-offline'}"></span>${u.online?'online':'offline'}
          ${u.blocked?'<span class="badge badge-blocked">blocked</span>':''}
        </div>
        <div class="user-meta">${u.online_count}/${u.device_count} devices online ${u.email?'· '+escHtml(u.email):''}</div>
        <div class="access-btns">
          <button class="btn btn-xs" data-uact="block" data-uid="${u.id}">block all</button>
          <button class="btn btn-xs" data-uact="allow" data-uid="${u.id}">allow all</button>
          <button class="btn btn-xs" data-uact="clear" data-uid="${u.id}">auto</button>
          <button class="btn btn-xs" data-udel="${u.id}">delete</button>
        </div>
      </div>`).join('');
    wrap.querySelectorAll('[data-uact]').forEach(b => b.addEventListener('click',
      () => userAccess(parseInt(b.dataset.uid), b.dataset.uact)));
    wrap.querySelectorAll('[data-udel]').forEach(b => b.addEventListener('click', async () => {
      if (!confirm('Delete this user? Devices stay but are unassigned.')) return;
      await fetch(`/api/users/${b.dataset.udel}`, { method: 'DELETE' }); loadUsers();
    }));
  } catch { /* ignore */ }
}
async function userAccess(uid, act) {
  if (act === 'clear') {
    const ovs = await (await fetch('/api/overrides')).json();
    await Promise.all(ovs.filter(o => o.kind === 'user' && o.target_id === String(uid))
      .map(o => fetch(`/api/overrides/${o.id}`, { method: 'DELETE' })));
  } else {
    await fetch('/api/overrides', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind: 'user', target_id: String(uid), action: act, reason: 'dashboard' }),
    });
  }
  setTimeout(loadUsers, 400);
}
document.getElementById('add-user-btn').addEventListener('click', async () => {
  const name = document.getElementById('new-user-name').value.trim();
  if (!name) return;
  await fetch('/api/users', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      name, color: document.getElementById('new-user-color').value,
      email: document.getElementById('new-user-email').value.trim(),
    }),
  });
  document.getElementById('new-user-name').value = '';
  document.getElementById('new-user-email').value = '';
  loadUsers();
});

// ── Schedules ──────────────────────────────────────────────────────────────
function minToTime(m) { return `${String(Math.floor(m/60)).padStart(2,'0')}:${String(m%60).padStart(2,'0')}`; }
function timeToMin(t) { const [h,m] = t.split(':').map(Number); return h*60 + (m||0); }
function maskDays(mask) { return WEEKDAYS.filter((_,i) => mask & (1<<i)).join(' '); }

function scheduleFormHtml(s) {
  s = s || { id:0, name:'', action:'block', weekday_mask:127, start_min:1200, end_min:1320, enabled:true };
  const dayChecks = WEEKDAYS.map((d,i) =>
    `<label class="day"><input type="checkbox" class="sf-day" data-bit="${i}" ${s.weekday_mask&(1<<i)?'checked':''}>${d}</label>`).join('');
  const targetChecks =
    _users.map(u => `<label class="tgt"><input type="checkbox" class="sf-tgt" data-kind="user" data-id="${u.id}" ${hasTarget(s,'user',String(u.id))?'checked':''}>👤 ${escHtml(u.name)}</label>`).join('') +
    _devices.map(d => `<label class="tgt"><input type="checkbox" class="sf-tgt" data-kind="device" data-id="${d.mac}" ${hasTarget(s,'device',d.mac)?'checked':''}>${escHtml(d.name||d.hostname||d.mac)}</label>`).join('');
  return `
    <input class="filter-input" id="sf-name" placeholder="Schedule name (e.g. Bedtime)" value="${escHtml(s.name)}">
    <select id="sf-action" class="cat-select">
      <option value="block" ${s.action==='block'?'selected':''}>block</option>
      <option value="allow" ${s.action==='allow'?'selected':''}>allow</option>
    </select>
    <span>from <input type="time" id="sf-start" value="${minToTime(s.start_min)}"></span>
    <span>to <input type="time" id="sf-end" value="${minToTime(s.end_min)}"></span>
    <label><input type="checkbox" id="sf-enabled" ${s.enabled?'checked':''}> enabled</label>
    <div class="days">${dayChecks}</div>
    <div class="targets"><div class="targets-label">Applies to:</div>${targetChecks || '<span class="empty">add users / devices first</span>'}</div>
    <button class="btn btn-primary btn-sm" id="sf-save" data-id="${s.id}">${s.id?'Save changes':'Create schedule'}</button>
    ${s.id?'<button class="btn btn-sm" id="sf-cancel">Cancel</button>':''}
  `;
}
function hasTarget(s, kind, id) { return (s.targets||[]).some(t => t.kind===kind && t.target_id===id); }

function bindSchedForm() {
  const save = document.getElementById('sf-save');
  if (!save) return;
  save.addEventListener('click', async () => {
    let mask = 0;
    document.querySelectorAll('.sf-day').forEach(c => { if (c.checked) mask |= (1 << parseInt(c.dataset.bit)); });
    const targets = [...document.querySelectorAll('.sf-tgt')].filter(c => c.checked)
      .map(c => ({ kind: c.dataset.kind, target_id: c.dataset.id }));
    const body = {
      name: document.getElementById('sf-name').value.trim() || 'Schedule',
      action: document.getElementById('sf-action').value,
      weekday_mask: mask,
      start_min: timeToMin(document.getElementById('sf-start').value),
      end_min: timeToMin(document.getElementById('sf-end').value),
      enabled: document.getElementById('sf-enabled').checked,
      targets,
    };
    const id = save.dataset.id;
    const url = id && id !== '0' ? `/api/schedules/${id}` : '/api/schedules';
    const method = id && id !== '0' ? 'PUT' : 'POST';
    await fetch(url, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    loadSchedules();
  });
  const cancel = document.getElementById('sf-cancel');
  if (cancel) cancel.addEventListener('click', () => renderSchedForm());
}
function renderSchedForm(s) {
  document.getElementById('sched-form').innerHTML = scheduleFormHtml(s);
  bindSchedForm();
}

async function loadSchedules() {
  // ensure users+devices present for the target picker
  if (_users.length === 0) { try { _users = await (await fetch('/api/users')).json(); } catch {} }
  if (_devices.length === 0) { try { _devices = await (await fetch('/api/devices')).json(); } catch {} }
  renderSchedForm();
  try {
    const list = await (await fetch('/api/schedules')).json();
    const wrap = document.getElementById('schedules-list');
    if (list.length === 0) { wrap.innerHTML = '<div class="empty">No schedules yet.</div>'; return; }
    wrap.innerHTML = list.map(s => `
      <div class="card sched-card ${s.active?'sched-active':''}">
        <div>
          <strong>${escHtml(s.name)}</strong>
          <span class="badge badge-${s.action==='block'?'blocked':'allowed'}">${s.action}</span>
          ${s.active?'<span class="badge badge-live">active now</span>':''}
          ${s.enabled?'':'<span class="badge badge-off">disabled</span>'}
        </div>
        <div class="sched-meta">${minToTime(s.start_min)}–${minToTime(s.end_min)} · ${maskDays(s.weekday_mask)||'never'} · ${s.targets.length} target(s)</div>
        <div class="access-btns">
          <button class="btn btn-xs" data-sedit="${s.id}">edit</button>
          <button class="btn btn-xs" data-sdel="${s.id}">delete</button>
        </div>
      </div>`).join('');
    wrap.querySelectorAll('[data-sedit]').forEach(b => b.addEventListener('click',
      () => renderSchedForm(list.find(x => x.id === parseInt(b.dataset.sedit)))));
    wrap.querySelectorAll('[data-sdel]').forEach(b => b.addEventListener('click', async () => {
      if (!confirm('Delete schedule?')) return;
      await fetch(`/api/schedules/${b.dataset.sdel}`, { method: 'DELETE' }); loadSchedules();
    }));
  } catch { /* ignore */ }
}

// ── Timeline ─────────────────────────────────────────────────────────────────
async function loadTimeline() {
  const hours = parseInt(document.getElementById('tl-hours').value);
  const byUser = document.getElementById('tl-by-user').checked;
  const wrap = document.getElementById('timeline-wrap');
  try {
    const sessions = await (await fetch(`/api/timeline?hours=${hours}`)).json();
    if (_users.length === 0) { try { _users = await (await fetch('/api/users')).json(); } catch {} }
    const t1 = Date.now();
    const t0 = t1 - hours * 3600 * 1000;
    const span = t1 - t0;

    // group sessions by row key
    const rows = new Map();  // key -> {label, segs:[]}
    for (const s of sessions) {
      let key, label;
      if (byUser) {
        const u = userById(s.user_id);
        key = u ? 'u' + u.id : 'unassigned';
        label = u ? u.name : 'unassigned';
      } else { key = s.mac; label = s.name; }
      if (!rows.has(key)) rows.set(key, { label, segs: [] });
      const start = Date.parse(s.start + 'Z') || Date.parse(s.start);
      const end = s.end ? (Date.parse(s.end + 'Z') || Date.parse(s.end)) : t1;
      rows.get(key).segs.push({ kind: s.kind, start, end });
    }
    if (rows.size === 0) { wrap.innerHTML = '<div class="empty">No sessions in this window.</div>'; return; }

    const axis = [];
    const step = span / 6;
    for (let i = 0; i <= 6; i++) axis.push(new Date(t0 + i*step).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}));

    let html = `<div class="tl-axis"><div class="tl-label"></div><div class="tl-track">${
      axis.map((a,i) => `<span class="tl-tick" style="left:${i/6*100}%">${a}</span>`).join('')}</div></div>`;
    for (const { label, segs } of [...rows.values()].sort((a,b)=>a.label.localeCompare(b.label))) {
      const bars = segs.map(sg => {
        const left = Math.max(0, (sg.start - t0) / span * 100);
        const right = Math.min(100, (sg.end - t0) / span * 100);
        const w = Math.max(0.4, right - left);
        if (right <= 0 || left >= 100) return '';
        return `<div class="tl-bar tl-${sg.kind}" style="left:${left}%;width:${w}%" title="${sg.kind}"></div>`;
      }).join('');
      html += `<div class="tl-row"><div class="tl-label">${escHtml(label)}</div><div class="tl-track">${bars}</div></div>`;
    }
    wrap.innerHTML = html;
  } catch {
    wrap.innerHTML = '<div class="empty">Failed to load timeline.</div>';
  }
}
document.getElementById('tl-hours').addEventListener('change', loadTimeline);
document.getElementById('tl-by-user').addEventListener('change', loadTimeline);

// ── Events ───────────────────────────────────────────────────────────────────
let _events = [];
let _evSortCol = 'ts';
let _evSortDir = -1;
let _evFilterType = '';
let _evFilterMac  = '';

function filteredEvents() {
  return _events.filter(e => {
    if (_evFilterType && e.event_type !== _evFilterType) return false;
    if (_evFilterMac  && !e.mac.toLowerCase().includes(_evFilterMac)) return false;
    return true;
  });
}
function applyEvSort() {
  _events.sort((a, b) => {
    const av = (a[_evSortCol] || '').toString().toLowerCase();
    const bv = (b[_evSortCol] || '').toString().toLowerCase();
    if (av < bv) return -_evSortDir;
    if (av > bv) return  _evSortDir;
    return 0;
  });
}
function updateEvSortHeaders() {
  document.querySelectorAll('#panel-events thead th[data-col-ev]').forEach(th => {
    th.classList.remove('sort-asc', 'sort-desc');
    if (th.dataset.colEv === _evSortCol) th.classList.add(_evSortDir === 1 ? 'sort-asc' : 'sort-desc');
  });
}
function renderEvents() {
  const tbody = document.getElementById('events-tbody');
  const visible = filteredEvents();
  const total = _events.length;
  document.getElementById('ev-filter-count').textContent =
    (visible.length < total) ? `${visible.length} of ${total}` : `${total}`;
  if (visible.length === 0) { tbody.innerHTML = '<tr><td colspan="6" class="empty">No matching events.</td></tr>'; return; }
  tbody.innerHTML = visible.map(e => `
    <tr>
      <td>${fmtDate(e.ts)}</td>
      <td><button class="mac-link" title="Go to device" data-mac="${e.mac}">${e.mac}</button></td>
      <td><span class="badge badge-${e.event_type}">${e.event_type.replace(/_/g,' ')}</span></td>
      <td>${fmtDetail(e.detail)}</td>
      <td>${e.category ? escHtml(e.category) : ''}</td>
      <td>${e.note ? escHtml(e.note) : ''}</td>
    </tr>`).join('');
  tbody.querySelectorAll('.mac-link').forEach(b => b.addEventListener('click', () => goToDevice(b.dataset.mac)));
  tbody.querySelectorAll('.ev-ip-link').forEach(b => b.addEventListener('click', () => pingIp(b.dataset.ip, b)));
}
document.querySelectorAll('#panel-events thead th[data-col-ev]').forEach(th => {
  th.addEventListener('click', () => {
    if (_evSortCol === th.dataset.colEv) { _evSortDir *= -1; } else { _evSortCol = th.dataset.colEv; _evSortDir = 1; }
    applyEvSort(); updateEvSortHeaders(); renderEvents();
  });
});
document.getElementById('ev-filter-type').addEventListener('change', e => { _evFilterType = e.target.value; renderEvents(); });
document.getElementById('ev-filter-mac').addEventListener('input', e => { _evFilterMac = e.target.value.toLowerCase().trim(); renderEvents(); });
document.getElementById('ev-filter-clear').addEventListener('click', () => {
  _evFilterType = ''; _evFilterMac = '';
  document.getElementById('ev-filter-type').value = '';
  document.getElementById('ev-filter-mac').value = '';
  renderEvents();
});
async function loadEvents() {
  const tbody = document.getElementById('events-tbody');
  try {
    _events = await (await fetch('/api/events?limit=200')).json();
    if (_events.length === 0) {
      tbody.innerHTML = '<tr><td colspan="6" class="empty">No events yet.</td></tr>';
      document.getElementById('ev-filter-count').textContent = '0';
      return;
    }
    applyEvSort(); updateEvSortHeaders(); renderEvents();
  } catch { tbody.innerHTML = '<tr><td colspan="6" class="empty">Failed to load events.</td></tr>'; }
}

// ── Scan / check ───────────────────────────────────────────────────────────
document.getElementById('scan-btn').addEventListener('click', async () => {
  const btn = document.getElementById('scan-btn');
  btn.innerHTML = '<span class="spinner"></span> Scanning…'; btn.disabled = true;
  try {
    const data = await (await fetch('/api/scan', { method: 'POST' })).json();
    btn.textContent = `Scan Now (${data.found} found)`;
    await loadDevices(); await loadEvents();
  } catch { btn.textContent = 'Scan failed'; }
  finally { btn.disabled = false; setTimeout(() => btn.textContent = 'Scan Now', 4000); }
});
document.getElementById('check-btn').addEventListener('click', async () => {
  const btn = document.getElementById('check-btn');
  btn.innerHTML = '<span class="spinner"></span> Checking…'; btn.disabled = true;
  try {
    const data = await (await fetch('/api/check-status', { method: 'POST' })).json();
    btn.textContent = `Check Status (↑${data.went_online} ↓${data.went_offline} / ${data.checked})`;
    await loadDevices(); await loadEvents();
  } catch { btn.textContent = 'Check failed'; }
  finally { btn.disabled = false; setTimeout(() => btn.textContent = 'Check Status', 5000); }
});

// ── Ping ─────────────────────────────────────────────────────────────────────
const IP_RE = /^(\d{1,3}\.){3}\d{1,3}$/;
async function pingIp(ip, btn) {
  const orig = btn.textContent; btn.disabled = true; btn.textContent = '…';
  try {
    const data = await (await fetch(`/api/ping/${encodeURIComponent(ip)}`, { method: 'POST' })).json();
    btn.textContent = orig;
    btn.classList.add(data.online ? 'ping-up' : 'ping-down');
    btn.title = data.online ? `${ip} is UP` : `${ip} is DOWN`;
    setTimeout(() => btn.classList.remove('ping-up', 'ping-down'), 3000);
    if (data.mac) {
      const idx = _devices.findIndex(d => d.mac === data.mac);
      if (idx !== -1) {
        _devices[idx].online = data.online;
        if (data.online) _devices[idx].last_seen = new Date().toISOString();
        renderDeviceRows();
      }
    }
  } catch { btn.textContent = orig; }
  finally { btn.disabled = false; }
}

// ── Helpers ────────────────────────────────────────────────────────────────
function fmtDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso + (iso.endsWith('Z') ? '' : 'Z'));
  return d.toLocaleString();
}
function fmtDetail(json) {
  try {
    const obj = JSON.parse(json || '{}');
    return Object.entries(obj).map(([k, v]) => {
      const val = IP_RE.test(String(v))
        ? `<button class="ip-link ev-ip-link" data-ip="${v}" title="Ping ${v}">${v}</button>`
        : escHtml(String(v));
      return `${escHtml(k)}: ${val}`;
    }).join(', ') || '—';
  } catch { return json || '—'; }
}
function escHtml(s) {
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

// ── Export / Import ──────────────────────────────────────────────────────────
document.getElementById('export-btn').addEventListener('click', () => {
  const a = document.createElement('a');
  a.href = '/api/export';
  a.download = 'netwatch_export.json';
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
});
document.getElementById('import-btn').addEventListener('click', () => document.getElementById('import-file').click());
document.getElementById('import-file').addEventListener('change', async function() {
  const file = this.files[0];
  if (!file) return;
  if (!confirm(`Import "${file.name}"? This DELETES all current devices, users, schedules and history.`)) { this.value = ''; return; }
  const btn = document.getElementById('import-btn'); btn.disabled = true; btn.textContent = 'Importing…';
  try {
    const form = new FormData(); form.append('file', file);
    const res = await fetch('/api/import', { method: 'POST', body: form });
    if (!res.ok) {
      let detail = res.statusText;
      try { detail = (await res.json()).detail || detail; } catch {}
      alert('Import failed: ' + detail); return;
    }
    const data = await res.json();
    const n = data.imported ? data.imported.devices : '?';
    btn.textContent = `Imported (${n} devices)`;
    await loadDevices(); await loadEvents();
    setTimeout(() => btn.textContent = 'Import DB', 4000);
  } catch (e) { alert('Import error: ' + e.message); btn.textContent = 'Import DB'; }
  finally { btn.disabled = false; this.value = ''; }
});

// ── Boot ───────────────────────────────────────────────────────────────────
loadSummary();
loadDevices();
loadEvents();
setInterval(() => {
  const active = document.querySelector('.tab-btn.active')?.dataset.tab;
  loadDevices(); loadEvents();
  if (active === 'dashboard') loadSummary();
  if (active === 'users') loadUsers();
  if (active === 'timeline') loadTimeline();
}, 30_000);
document.getElementById('last-refresh').textContent = 'auto-refresh 30s';
