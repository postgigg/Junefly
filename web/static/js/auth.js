/**
 * SignalFM — Login/signup form validation.
 */

document.addEventListener('DOMContentLoaded', () => {
  // Password confirmation check
  const form = document.querySelector('.auth-form');
  if (!form) return;

  const password = form.querySelector('#password');
  const confirm = form.querySelector('#password_confirm');

  if (password && confirm) {
    form.addEventListener('submit', (e) => {
      if (password.value !== confirm.value) {
        e.preventDefault();
        confirm.setCustomValidity('Passwords do not match');
        confirm.reportValidity();
      } else {
        confirm.setCustomValidity('');
      }
    });

    confirm.addEventListener('input', () => {
      if (password.value !== confirm.value) {
        confirm.setCustomValidity('Passwords do not match');
      } else {
        confirm.setCustomValidity('');
      }
    });
  }
});
