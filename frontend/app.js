/* ─────────────────────────────────────────────────────────────────────────────
   Photo Classification Platform — Frontend
   Vanilla JS SPA, no framework dependencies.
   All API calls go through the nginx reverse proxy (same origin).
───────────────────────────────────────────────────────────────────────────── */

const API = {
  register: (body) => post('/auth/register', body),
  login:    (body) => post('/auth/login', body),
  me:       ()     => get('/auth/me'),
  createSubmission: (form) => postForm('/submissions', form),
  mySubmissions:    ()     => get('/submissions/me'),
  adminList: (params)      => get('/admin/submissions?' + new URLSearchParams(params)),
  adminGet:  (id)          => get(`/admin/submissions/${id}`),
};

// ─── State ────────────────────────────────────────────────────────────────────

const state = {
  token: localStorage.getItem('token') || null,
  user:  JSON.parse(localStorage.getItem('user') || 'null'),
  activeTab: 'submit',
  adminPage: 1,
  adminFilters: {},
  adminTotal: 0,
  adminPages: 1,
};

// ─── HTTP helpers ─────────────────────────────────────────────────────────────

function authHeaders() {
  return state.token ? { Authorization: `Bearer ${state.token}` } : {};
}

async function request(method, path, body, isForm) {
  const opts = {
    method,
    headers: { ...authHeaders() },
  };
  if (body) {
    if (isForm) {
      opts.body = body;
    } else {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(body);
    }
  }
  const res = await fetch(path, opts);
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw { status: res.status, detail: data.detail || 'Request failed' };
  return data;
}

const get      = (path)        => request('GET', path);
const post     = (path, body)  => request('POST', path, body, false);
const postForm = (path, form)  => request('POST', path, form, true);

// ─── Auth helpers ─────────────────────────────────────────────────────────────

function saveAuth(token, user) {
  state.token = token;
  state.user  = user;
  localStorage.setItem('token', token);
  localStorage.setItem('user', JSON.stringify(user));
}

function clearAuth() {
  state.token = null;
  state.user  = null;
  localStorage.removeItem('token');
  localStorage.removeItem('user');
}

// ─── DOM helpers ─────────────────────────────────────────────────────────────

const $  = (sel, ctx = document) => ctx.querySelector(sel);
const $$ = (sel, ctx = document) => [...ctx.querySelectorAll(sel)];

function show(el) { el?.classList.remove('hidden'); }
function hide(el) { el?.classList.add('hidden'); }
function toggle(el, visible) { el?.classList.toggle('hidden', !visible); }

function showAlert(container, msg, type = 'error') {
  const el = $(container);
  if (!el) return;
  el.innerHTML = `<div class="alert alert-${type}">${escHtml(msg)}</div>`;
}
function clearAlert(container) {
  const el = $(container);
  if (el) el.innerHTML = '';
}

function escHtml(s) {
  return String(s)
    .replace(/&/g,'&amp;').replace(/</g,'&lt;')
    .replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

function fmtDate(iso) {
  return new Date(iso).toLocaleDateString(undefined, { year:'numeric', month:'short', day:'numeric' });
}

function qualityBadge(q) {
  const map = { high: 'badge-green', medium: 'badge-yellow', low: 'badge-blue' };
  return `<span class="badge ${map[q] || 'badge-blue'}">${q}</span>`;
}

function colorSwatches(colors = []) {
  return colors.map(c =>
    `<span class="color-swatch" style="background:${escHtml(c)}" title="${escHtml(c)}"></span>`
  ).join('');
}

// ─── Render ───────────────────────────────────────────────────────────────────

function renderApp() {
  const isLoggedIn = !!state.token;
  toggle($('#auth-page'), !isLoggedIn);
  toggle($('#app-page'), isLoggedIn);

  if (isLoggedIn) {
    $('#nav-email').textContent = state.user?.email || '';
    toggle($('#tab-admin'), state.user?.role === 'admin');
    renderTab(state.activeTab);
  }
}

function renderTab(tab) {
  state.activeTab = tab;
  $$('.nav-tab').forEach(t => t.classList.toggle('active', t.dataset.tab === tab));
  $$('.tab-panel').forEach(p => p.classList.toggle('hidden', p.id !== `panel-${tab}`));

  if (tab === 'mine') loadMySubmissions();
  if (tab === 'admin') { state.adminPage = 1; loadAdminSubmissions(); }
}

// ─── Auth forms ───────────────────────────────────────────────────────────────

function initAuthForms() {
  const loginForm    = $('#login-form');
  const registerForm = $('#register-form');
  const showRegBtn   = $('#show-register');
  const showLoginBtn = $('#show-login');

  showRegBtn?.addEventListener('click', () => {
    hide(loginForm);
    show(registerForm);
    clearAlert('#auth-alert');
  });
  showLoginBtn?.addEventListener('click', () => {
    hide(registerForm);
    show(loginForm);
    clearAlert('#auth-alert');
  });

  loginForm?.addEventListener('submit', async (e) => {
    e.preventDefault();
    clearAlert('#auth-alert');
    const btn = $('#login-btn');
    btn.disabled = true;
    btn.textContent = 'Signing in…';
    try {
      const data = await API.login({
        email: $('#login-email').value.trim(),
        password: $('#login-password').value,
      });
      await afterLogin(data.access_token);
    } catch (err) {
      showAlert('#auth-alert', err.detail || 'Login failed');
    } finally {
      btn.disabled = false;
      btn.textContent = 'Sign In';
    }
  });

  registerForm?.addEventListener('submit', async (e) => {
    e.preventDefault();
    clearAlert('#auth-alert');
    const btn = $('#register-btn');
    btn.disabled = true;
    btn.textContent = 'Creating account…';
    try {
      const data = await API.register({
        email: $('#reg-email').value.trim(),
        password: $('#reg-password').value,
      });
      await afterLogin(data.access_token);
    } catch (err) {
      showAlert('#auth-alert', err.detail || 'Registration failed');
    } finally {
      btn.disabled = false;
      btn.textContent = 'Create Account';
    }
  });
}

async function afterLogin(token) {
  state.token = token;
  const user = await API.me();
  saveAuth(token, user);
  renderApp();
}

// ─── Submit Photo ─────────────────────────────────────────────────────────────

function initSubmitForm() {
  const dropzone = $('#photo-dropzone');
  const fileInput = $('#photo-input');
  const preview  = $('#photo-preview-wrap');
  const previewImg = $('#photo-preview-img');
  const removeBtn  = $('#remove-photo');
  let selectedFile = null;

  dropzone?.addEventListener('click', () => fileInput?.click());
  dropzone?.addEventListener('dragover', (e) => { e.preventDefault(); dropzone.classList.add('drag-over'); });
  dropzone?.addEventListener('dragleave', () => dropzone.classList.remove('drag-over'));
  dropzone?.addEventListener('drop', (e) => {
    e.preventDefault();
    dropzone.classList.remove('drag-over');
    const file = e.dataTransfer.files[0];
    if (file) setPhotoFile(file);
  });

  fileInput?.addEventListener('change', () => {
    if (fileInput.files[0]) setPhotoFile(fileInput.files[0]);
  });

  function setPhotoFile(file) {
    selectedFile = file;
    const url = URL.createObjectURL(file);
    previewImg.src = url;
    show(preview);
    $('#dropzone-hint').textContent = file.name;
  }

  removeBtn?.addEventListener('click', (e) => {
    e.stopPropagation();
    selectedFile = null;
    fileInput.value = '';
    previewImg.src = '';
    hide(preview);
    $('#dropzone-hint').textContent = 'Click to choose or drag & drop';
  });

  $('#submit-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    clearAlert('#submit-alert');

    if (!selectedFile) {
      showAlert('#submit-alert', 'Please select a photo.');
      return;
    }

    const btn = $('#submit-btn');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> Submitting…';

    const fd = new FormData();
    fd.append('photo', selectedFile, selectedFile.name);
    fd.append('name', $('#sub-name').value.trim());
    fd.append('age', $('#sub-age').value);
    fd.append('place_of_living', $('#sub-place').value.trim());
    fd.append('gender', $('#sub-gender').value);
    fd.append('country_of_origin', $('#sub-country').value.trim());
    const desc = $('#sub-desc').value.trim();
    if (desc) fd.append('description', desc);

    try {
      await API.createSubmission(fd);
      showAlert('#submit-alert', 'Submission created successfully!', 'success');
      e.target.reset();
      selectedFile = null;
      fileInput.value = '';
      previewImg.src = '';
      hide(preview);
      $('#dropzone-hint').textContent = 'Click to choose or drag & drop';
    } catch (err) {
      showAlert('#submit-alert', err.detail || 'Submission failed');
    } finally {
      btn.disabled = false;
      btn.textContent = 'Submit';
    }
  });
}

// ─── My Submissions ───────────────────────────────────────────────────────────

async function loadMySubmissions() {
  const container = $('#mine-grid');
  if (!container) return;
  container.innerHTML = '<div class="text-center mt-4"><span class="spinner"></span></div>';

  try {
    const submissions = await API.mySubmissions();
    if (submissions.length === 0) {
      container.innerHTML = `
        <div class="empty-state">
          <div class="empty-icon">📷</div>
          <h3>No submissions yet</h3>
          <p>Use the Submit Photo tab to add your first one.</p>
        </div>`;
      return;
    }
    container.innerHTML = submissions.map(renderSubmissionCard).join('');
  } catch (err) {
    container.innerHTML = `<div class="alert alert-error">${escHtml(err.detail || 'Failed to load submissions')}</div>`;
  }
}

function renderSubmissionCard(s) {
  const photo = s.photo_url
    ? `<img class="photo-thumb" src="${escHtml(s.photo_url)}" alt="photo" loading="lazy" onerror="this.parentNode.innerHTML='<div class=\\'photo-placeholder\\'>🖼</div>'">`
    : `<div class="photo-placeholder">🖼</div>`;

  const clf = s.classification_result;
  const classHtml = clf ? `
    <div class="classification">
      <div class="flex justify-between">
        <span>${clf.category}</span>
        ${qualityBadge(clf.image_quality)}
      </div>
      <div class="colors-row mt-2">${colorSwatches(clf.dominant_colors)}</div>
    </div>` : '';

  return `
    <div class="submission-card" data-id="${s.id}">
      ${photo}
      <div class="card-body">
        <div class="card-name">${escHtml(s.name)}</div>
        <div class="card-meta">
          ${s.age} yrs · ${escHtml(s.gender)}<br>
          ${escHtml(s.place_of_living)}, ${escHtml(s.country_of_origin)}<br>
          ${fmtDate(s.created_at)}
        </div>
        ${classHtml}
      </div>
    </div>`;
}

// ─── Admin Panel ──────────────────────────────────────────────────────────────

function initAdminFilters() {
  $('#admin-filter-form')?.addEventListener('submit', (e) => {
    e.preventDefault();
    state.adminPage = 1;
    collectAdminFilters();
    loadAdminSubmissions();
  });
  $('#admin-filter-reset')?.addEventListener('click', () => {
    $('#admin-filter-form')?.reset();
    state.adminFilters = {};
    state.adminPage = 1;
    loadAdminSubmissions();
  });
}

function collectAdminFilters() {
  const f = {};
  const ageMin = $('#f-age-min')?.value; if (ageMin) f.age_min = ageMin;
  const ageMax = $('#f-age-max')?.value; if (ageMax) f.age_max = ageMax;
  const gender  = $('#f-gender')?.value; if (gender) f.gender = gender;
  const country = $('#f-country')?.value; if (country) f.country_of_origin = country;
  const from    = $('#f-date-from')?.value; if (from) f.created_from = from;
  const to      = $('#f-date-to')?.value;   if (to)   f.created_to = to;
  state.adminFilters = f;
}

async function loadAdminSubmissions() {
  const tbody  = $('#admin-tbody');
  const pageInfo = $('#admin-page-info');
  if (!tbody) return;

  tbody.innerHTML = `<tr><td colspan="7" class="text-center"><span class="spinner"></span></td></tr>`;

  const params = { ...state.adminFilters, page: state.adminPage, page_size: 15 };
  try {
    const data = await API.adminList(params);
    state.adminTotal = data.total;
    state.adminPages = data.pages;

    if (pageInfo) pageInfo.textContent = `Page ${data.page} of ${data.pages} (${data.total} total)`;

    // Prev / Next buttons
    const prevBtn = $('#admin-prev');
    const nextBtn = $('#admin-next');
    if (prevBtn) prevBtn.disabled = state.adminPage <= 1;
    if (nextBtn) nextBtn.disabled = state.adminPage >= state.adminPages;

    if (data.items.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="text-center text-muted" style="padding:32px">No submissions found</td></tr>`;
      return;
    }

    tbody.innerHTML = data.items.map(s => `
      <tr>
        <td>
          ${s.photo_url
            ? `<img class="table-thumb" src="${escHtml(s.photo_url)}" alt="photo" loading="lazy" onerror="this.parentNode.innerHTML='<div class=\\'table-placeholder\\'>🖼</div>'">`
            : `<div class="table-placeholder">🖼</div>`}
        </td>
        <td><strong>${escHtml(s.name)}</strong></td>
        <td>${s.age}</td>
        <td>${escHtml(s.gender)}</td>
        <td>${escHtml(s.country_of_origin)}</td>
        <td>${fmtDate(s.created_at)}</td>
        <td>
          <button class="btn btn-sm btn-outline view-btn" data-id="${s.id}">View</button>
        </td>
      </tr>`).join('');

    $$('.view-btn', tbody).forEach(btn => {
      btn.addEventListener('click', () => openDetailModal(btn.dataset.id));
    });
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="7"><div class="alert alert-error">${escHtml(err.detail || 'Failed to load')}</div></td></tr>`;
  }
}

function initAdminPagination() {
  $('#admin-prev')?.addEventListener('click', () => {
    if (state.adminPage > 1) { state.adminPage--; loadAdminSubmissions(); }
  });
  $('#admin-next')?.addEventListener('click', () => {
    if (state.adminPage < state.adminPages) { state.adminPage++; loadAdminSubmissions(); }
  });
}

// ─── Detail modal ─────────────────────────────────────────────────────────────

async function openDetailModal(id) {
  try {
    const s = await API.adminGet(id);
    const clf = s.classification_result;

    const modal = document.createElement('div');
    modal.className = 'modal-backdrop';
    modal.innerHTML = `
      <div class="modal">
        <div class="modal-header">
          <h3>${escHtml(s.name)}</h3>
          <button class="btn btn-ghost close-modal">✕</button>
        </div>
        <div class="modal-body">
          ${s.photo_url
            ? `<img class="modal-photo" src="${escHtml(s.photo_url)}" alt="photo">`
            : `<div class="photo-placeholder" style="height:180px;border-radius:8px;margin-bottom:12px">🖼</div>`}
          <div class="flex gap-3" style="flex-wrap:wrap;margin-bottom:12px">
            <span class="text-muted">Age: <strong>${s.age}</strong></span>
            <span class="text-muted">Gender: <strong>${escHtml(s.gender)}</strong></span>
            <span class="text-muted">From: <strong>${escHtml(s.country_of_origin)}</strong></span>
            <span class="text-muted">Lives in: <strong>${escHtml(s.place_of_living)}</strong></span>
          </div>
          ${s.description ? `<p class="text-muted text-sm mb-4">${escHtml(s.description)}</p>` : ''}
          ${clf ? `
            <div class="card" style="padding:12px">
              <h3 class="mb-4">Classification</h3>
              <div class="flex gap-3" style="flex-wrap:wrap">
                <span>Category: <strong>${escHtml(clf.category)}</strong></span>
                <span>Quality: ${qualityBadge(clf.image_quality)}</span>
                <span>Person: <strong>${clf.contains_person ? 'Yes' : 'No'}</strong></span>
              </div>
              <div class="flex items-center gap-2 mt-2">
                <span class="text-muted text-sm">Colors:</span>
                <div class="colors-row">${colorSwatches(clf.dominant_colors)}</div>
              </div>
            </div>` : ''}
          <div class="text-muted text-sm mt-4">Submitted ${fmtDate(s.created_at)}</div>
        </div>
        <div class="modal-footer">
          <button class="btn btn-outline close-modal">Close</button>
        </div>
      </div>`;

    document.body.appendChild(modal);
    modal.querySelectorAll('.close-modal').forEach(b => b.addEventListener('click', () => modal.remove()));
    modal.addEventListener('click', (e) => { if (e.target === modal) modal.remove(); });
  } catch (err) {
    alert(err.detail || 'Failed to load submission details');
  }
}

// ─── Bootstrap ───────────────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
  initAuthForms();
  initSubmitForm();
  initAdminFilters();
  initAdminPagination();

  // Tab navigation
  $$('.nav-tab').forEach(tab => {
    tab.addEventListener('click', () => renderTab(tab.dataset.tab));
  });

  // Mobile nav select
  $('#mobile-nav')?.addEventListener('change', (e) => renderTab(e.target.value));

  // Logout
  $('#logout-btn')?.addEventListener('click', () => {
    clearAuth();
    renderApp();
  });

  renderApp();
});
