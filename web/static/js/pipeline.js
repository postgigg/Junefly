/**
 * Pipeline trigger — "Run Signals Now" button logic
 */
document.addEventListener('DOMContentLoaded', function() {
  var btn = document.getElementById('btn-run-pipeline');
  if (!btn) return;

  btn.addEventListener('click', function() {
    var overlay = document.getElementById('pipeline-overlay');
    var msg = document.getElementById('pipeline-msg');
    var title = document.getElementById('pipeline-title');
    var steps = ['step-data','step-model','step-forecast','step-store'];

    btn.disabled = true;
    overlay.classList.add('active');

    var currentStep = 0;
    var stepTimer = setInterval(function() {
      if (currentStep > 0 && currentStep <= steps.length) {
        document.getElementById(steps[currentStep - 1]).classList.remove('active');
        document.getElementById(steps[currentStep - 1]).classList.add('done');
      }
      if (currentStep < steps.length) {
        document.getElementById(steps[currentStep]).classList.add('active');
        currentStep++;
      }
    }, 8000);

    fetch('/api/v1/run-pipeline', { method: 'POST' })
      .then(function(resp) { return resp.json(); })
      .then(function(data) {
        if (data.status === 'already_running') {
          msg.textContent = 'Pipeline already in progress...';
        } else {
          msg.textContent = 'This may take a few minutes...';
        }

        var poll = setInterval(function() {
          fetch('/api/v1/pipeline-status')
            .then(function(r) { return r.json(); })
            .then(function(status) {
              if (!status.running) {
                clearInterval(poll);
                clearInterval(stepTimer);

                if (status.last_result === 'success') {
                  steps.forEach(function(s) {
                    document.getElementById(s).classList.remove('active');
                    document.getElementById(s).classList.add('done');
                  });
                  title.textContent = 'Signals Ready';
                  msg.textContent = 'Reloading dashboard...';
                  setTimeout(function() { window.location.reload(); }, 1000);
                } else {
                  title.textContent = 'Pipeline Failed';
                  msg.textContent = status.last_error || 'Check server logs for details.';
                  setTimeout(function() {
                    overlay.classList.remove('active');
                    btn.disabled = false;
                    steps.forEach(function(s) {
                      document.getElementById(s).classList.remove('active');
                      document.getElementById(s).classList.remove('done');
                    });
                    document.getElementById(steps[0]).classList.add('active');
                  }, 4000);
                }
              }
            })
            .catch(function() { /* keep polling */ });
        }, 2000);
      })
      .catch(function() {
        clearInterval(stepTimer);
        title.textContent = 'Error';
        msg.textContent = 'Could not reach server. Try again.';
        setTimeout(function() {
          overlay.classList.remove('active');
          btn.disabled = false;
        }, 3000);
      });
  });
});
