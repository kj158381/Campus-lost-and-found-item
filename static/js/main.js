/* Campus Lost & Found — shared JS */
const CSRF = document.querySelector('meta[name="csrf"]')?.content || '';

async function api(url, opts = {}) {
  const o = { headers: { 'X-CSRF-Token': CSRF, 'Content-Type': 'application/json' }, ...opts };
  const r = await fetch(url, o);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || 'Request failed');
  return data;
}

/* Theme */
function applyTheme(t) {
  const dark = t === 'dark' || (t === 'system' && matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.classList.toggle('dark', dark);
  const ic = document.getElementById('theme-icon');
  if (ic) ic.textContent = dark ? 'light_mode' : 'dark_mode';
}
function toggleTheme() {
  const next = document.documentElement.classList.contains('dark') ? 'light' : 'dark';
  localStorage.setItem('clf_theme', next); applyTheme(next);
}

/* Sidebar (mobile) */
function toggleSidebar(force) {
  const sb = document.getElementById('sidebar'), sc = document.getElementById('scrim');
  const open = force !== undefined ? force : !sb.classList.contains('open');
  sb.classList.toggle('open', open); sc.classList.toggle('show', open);
}

/* Live badge polling */
async function pollCounts() {
  try {
    const c = await api('/api/counts', { headers: {} });
    setBadge('badge-notes', c.notifications); setBadge('badge-msgs', c.messages);
  } catch (e) { /* signed out or offline */ }
}
function setBadge(id, n) {
  const el = document.getElementById(id); if (!el) return;
  el.textContent = n > 99 ? '99+' : n; el.classList.toggle('hidden', !n);
}

/* Image dropzone with preview */
function initDropzone() {
  const dz = document.getElementById('dropzone'); if (!dz) return;
  const upload = document.getElementById('image-upload');
  const camera = document.getElementById('camera-capture');
  const cameraBtn = document.getElementById('open-camera');
  const galleryBtn = document.getElementById('open-gallery');
  const render = (file, source) => {
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) {
      alert('Image must be under 5 MB. Please choose a smaller photo.');
      source.value = ''; return;
    }
    const previewUrl = URL.createObjectURL(file);
    const content = dz.querySelector('.dz-content');
    content.innerHTML = '';
    const img = document.createElement('img');
    img.src = previewUrl; img.alt = 'Selected item photo preview';
    const caption = document.createElement('div');
    caption.className = 'text-xs'; caption.textContent = file.name + ' · ready to attach';
    content.append(img, caption);
    dz.classList.add('has-photo');
  };
  dz.addEventListener('click', () => upload.click());
  dz.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); upload.click(); } });
  cameraBtn?.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); camera.click(); });
  galleryBtn?.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); upload.click(); });
  [upload, camera].forEach(input => input?.addEventListener('change', () => render(input.files[0], input)));
  ['dragenter', 'dragover'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.add('drag'); }));
  ['dragleave', 'drop'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.remove('drag'); }));
  dz.addEventListener('drop', e => {
    const file = e.dataTransfer.files[0]; if (!file) return;
    try { upload.files = e.dataTransfer.files; render(file, upload); }
    catch (_) { alert('Please use Upload photo to select this image.'); }
  });
}

/* Confirm-on-submit helper: <form data-confirm="Are you sure?"> */
document.addEventListener('submit', e => {
  const msg = e.target.dataset?.confirm;
  if (msg && !confirm(msg)) e.preventDefault();
});

document.addEventListener('DOMContentLoaded', () => {
  applyTheme(localStorage.getItem('clf_theme') || 'light');
  initDropzone();
  setTimeout(() => document.querySelectorAll('.flash').forEach(f => f.remove()), 5000);
  if (document.getElementById('badge-notes')) { setInterval(pollCounts, 20000); }
});
