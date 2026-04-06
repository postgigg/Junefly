/**
 * SignalFM — Minimal vanilla JS for UI interactions.
 * No framework. No build step.
 */

// ── Horizon tab switching ────────────────────────────────────────────────
function switchHorizon(btn, contract, horizon) {
  // Deactivate all tabs for this contract
  const card = btn.closest('.signal-card');
  card.querySelectorAll('.horizon-tab').forEach(t => t.classList.remove('active'));
  card.querySelectorAll('.horizon-content').forEach(c => c.classList.remove('active'));

  // Activate selected
  btn.classList.add('active');
  const content = document.getElementById(`horizon-${contract}-${horizon}`);
  if (content) content.classList.add('active');
}

// ── Contract filter (dashboard) ──────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  const filter = document.getElementById('contract-filter');
  if (filter) {
    filter.addEventListener('change', () => {
      const val = filter.value;
      document.querySelectorAll('.signal-card[data-contract]').forEach(card => {
        if (val === 'all' || card.dataset.contract === val) {
          card.style.display = '';
        } else {
          card.style.display = 'none';
        }
      });
    });
  }

  // ── Stale banner dismiss ───────────────────────────────────────────────
  document.querySelectorAll('.stale-banner-close').forEach(btn => {
    btn.addEventListener('click', () => {
      btn.closest('.stale-banner').style.display = 'none';
    });
  });

  // ── Mobile nav toggle ──────────────────────────────────────────────────
  const navToggle = document.querySelector('.nav-toggle');
  const navMenu = document.querySelector('.nav-menu');
  if (navToggle && navMenu) {
    navToggle.addEventListener('click', () => {
      navMenu.classList.toggle('nav-menu-open');
      navToggle.classList.toggle('nav-toggle-active');
    });
  }

  // ── Tooltips ───────────────────────────────────────────────────────────
  document.querySelectorAll('.tooltip-trigger').forEach(el => {
    el.addEventListener('mouseenter', () => {
      const text = el.dataset.tooltip;
      if (!text) return;
      const tip = document.createElement('div');
      tip.className = 'tooltip';
      tip.textContent = text;
      el.appendChild(tip);
    });
    el.addEventListener('mouseleave', () => {
      const tip = el.querySelector('.tooltip');
      if (tip) tip.remove();
    });
  });
});
