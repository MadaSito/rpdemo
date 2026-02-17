/* ═══════════════════════════════════════════════
   ReadyPackets Portal — Core JavaScript
   Theme, Nav, Notifications, File Upload, A11y
   ═══════════════════════════════════════════════ */

// ── Theme System ──
(function initTheme() {
  var saved = localStorage.getItem('rp-theme') || 'system';
  applyTheme(saved);
  updateToggleUI(saved);
})();

function setTheme(mode) {
  localStorage.setItem('rp-theme', mode);
  applyTheme(mode);
  updateToggleUI(mode);
  announce('Theme changed to ' + (mode === 'system' ? 'system default' : mode));
}

function applyTheme(mode) {
  var theme = mode;
  if (mode === 'system') {
    theme = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }
  document.documentElement.setAttribute('data-theme', theme);
}

function updateToggleUI(mode) {
  document.querySelectorAll('.theme-toggle-btn').forEach(function(btn) {
    var isActive = btn.getAttribute('data-theme-mode') === mode;
    btn.classList.toggle('active', isActive);
    btn.setAttribute('aria-pressed', isActive);
  });
}

window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function() {
  if ((localStorage.getItem('rp-theme') || 'system') === 'system') applyTheme('system');
});

// ── Mobile Navigation ──
document.addEventListener('DOMContentLoaded', function() {
  var burger = document.getElementById('portalBurger');
  var links = document.getElementById('portalNavLinks');
  if (burger && links) {
    burger.addEventListener('click', function() {
      links.classList.toggle('open');
      var isOpen = links.classList.contains('open');
      burger.setAttribute('aria-expanded', isOpen);
      announce(isOpen ? 'Menu opened' : 'Menu closed');
    });
  }

  // Escape closes mobile nav
  document.addEventListener('keydown', function(e) {
    if (e.key === 'Escape' && links && links.classList.contains('open')) {
      links.classList.remove('open');
      burger.setAttribute('aria-expanded', 'false');
      burger.focus();
    }
  });

  // Auto-dismiss flash messages
  setTimeout(function() {
    document.querySelectorAll('.flash').forEach(function(el) {
      el.style.opacity = '0';
      el.style.transform = 'translateY(-8px)';
      setTimeout(function() { el.remove(); }, 300);
    });
  }, 5000);

  // Poll unread notification count
  pollNotifications();
  setInterval(pollNotifications, 30000);

  // Initialize file dropzones
  initDropzones();
});

// ── Notifications Badge ──
function pollNotifications() {
  var badge = document.getElementById('inboxBadge');
  if (!badge) return;
  fetch('/api/notifications/unread-count', { credentials: 'same-origin' })
    .then(function(r) { return r.json(); })
    .then(function(data) {
      if (data.count > 0) {
        badge.textContent = data.count > 99 ? '99+' : data.count;
        badge.style.display = 'inline-flex';
        badge.setAttribute('aria-label', data.count + ' unread messages');
      } else {
        badge.style.display = 'none';
      }
    })
    .catch(function() {});
}

// ── File Upload Dropzone ──
function initDropzones() {
  document.querySelectorAll('.dropzone').forEach(function(zone) {
    var input = zone.querySelector('input[type="file"]');
    if (!input) return;

    zone.addEventListener('click', function() { input.click(); });
    zone.addEventListener('dragover', function(e) { e.preventDefault(); zone.classList.add('dragover'); });
    zone.addEventListener('dragleave', function() { zone.classList.remove('dragover'); });
    zone.addEventListener('drop', function(e) {
      e.preventDefault();
      zone.classList.remove('dragover');
      if (e.dataTransfer.files.length) {
        input.files = e.dataTransfer.files;
        handleFileUpload(input);
      }
    });
    input.addEventListener('change', function() { handleFileUpload(input); });
  });
}

function handleFileUpload(input) {
  var form = input.closest('form');
  if (!form) return;
  var formData = new FormData(form);
  var statusEl = form.querySelector('.upload-status');

  fetch(form.action || '/portal/files/upload', {
    method: 'POST',
    body: formData,
    credentials: 'same-origin',
  })
    .then(function(r) { return r.json(); })
    .then(function(data) {
      if (data.success) {
        announce('File uploaded successfully');
        if (statusEl) statusEl.textContent = 'Uploaded: ' + data.filename;
        setTimeout(function() { location.reload(); }, 1000);
      } else {
        announce('Upload failed: ' + (data.error || 'Unknown error'));
        if (statusEl) statusEl.textContent = 'Error: ' + (data.error || 'Upload failed');
      }
    })
    .catch(function(err) {
      announce('Upload failed');
      if (statusEl) statusEl.textContent = 'Upload failed. Please try again.';
    });
}

// ── AJAX helpers ──
function apiPost(url, data) {
  var csrfToken = document.querySelector('meta[name="csrf-token"]');
  var headers = { 'Content-Type': 'application/json' };
  if (csrfToken) headers['X-CSRFToken'] = csrfToken.content;
  return fetch(url, {
    method: 'POST',
    headers: headers,
    body: JSON.stringify(data),
    credentials: 'same-origin',
  }).then(function(r) { return r.json(); });
}

function markNotificationRead(notifId) {
  apiPost('/portal/inbox/' + notifId + '/read', {}).then(function(data) {
    if (data.success) {
      var row = document.querySelector('[data-notif-id="' + notifId + '"]');
      if (row) row.classList.add('read');
      pollNotifications();
    }
  });
}

// ── Live Announcer (screen readers) ──
function announce(message) {
  var el = document.getElementById('liveAnnouncer');
  if (el) {
    el.textContent = '';
    setTimeout(function() { el.textContent = message; }, 100);
  }
}
