/**
 * SignalFM — Next-update countdown timer.
 */

(function () {
  const el = document.getElementById('countdown');
  if (!el) return;

  const targetISO = el.dataset.target;
  if (!targetISO) return;

  const target = new Date(targetISO);

  function update() {
    const now = new Date();
    let diff = Math.max(0, Math.floor((target - now) / 1000));

    if (diff <= 0) {
      el.textContent = 'Updating...';
      return;
    }

    const hours = Math.floor(diff / 3600);
    diff %= 3600;
    const mins = Math.floor(diff / 60);
    const secs = diff % 60;

    el.textContent =
      String(hours).padStart(2, '0') + ':' +
      String(mins).padStart(2, '0') + ':' +
      String(secs).padStart(2, '0');
  }

  update();
  setInterval(update, 1000);
})();
