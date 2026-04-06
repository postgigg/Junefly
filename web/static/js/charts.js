/**
 * SignalFM — Lightweight chart rendering using Canvas 2D.
 * No external library dependency for simple charts.
 */

/**
 * Render calibration chart on a canvas element.
 * @param {string} canvasId - Canvas element ID
 * @param {Object} calibrationData - {bucket_label: {count, actual_rate}}
 */
function renderCalibrationChart(canvasId, calibrationData) {
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;

  const ctx = canvas.getContext('2d');
  const W = canvas.width;
  const H = canvas.height;
  const PAD = { top: 30, right: 30, bottom: 50, left: 60 };
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;

  // Colors from Midnight Terminal
  const BG = '#1E222D';
  const GRID = 'rgba(54, 58, 69, 0.4)';
  const TEXT = '#787B86';
  const ACCENT = '#2962FF';
  const PERFECT = 'rgba(255, 255, 255, 0.2)';

  // Clear
  ctx.fillStyle = BG;
  ctx.fillRect(0, 0, W, H);

  // Parse buckets into [midpoint, actual_rate] pairs
  const points = [];
  const bucketKeys = Object.keys(calibrationData).sort();
  for (const key of bucketKeys) {
    const match = key.match(/(\d+)-(\d+)%/);
    if (!match) continue;
    const lo = parseInt(match[1]) / 100;
    const hi = parseInt(match[2]) / 100;
    const mid = (lo + hi) / 2;
    points.push({
      x: mid,
      y: calibrationData[key].actual_rate,
      count: calibrationData[key].count,
      label: key,
    });
  }

  // Helper: data -> canvas coords
  function toX(v) { return PAD.left + v * plotW; }
  function toY(v) { return PAD.top + (1 - v) * plotH; }

  // Grid lines
  ctx.strokeStyle = GRID;
  ctx.lineWidth = 1;
  for (let i = 0; i <= 10; i++) {
    const v = i / 10;
    // Horizontal
    ctx.beginPath();
    ctx.moveTo(toX(0), toY(v));
    ctx.lineTo(toX(1), toY(v));
    ctx.stroke();
    // Vertical
    ctx.beginPath();
    ctx.moveTo(toX(v), toY(0));
    ctx.lineTo(toX(v), toY(1));
    ctx.stroke();
  }

  // Perfect calibration diagonal
  ctx.strokeStyle = PERFECT;
  ctx.lineWidth = 2;
  ctx.setLineDash([6, 4]);
  ctx.beginPath();
  ctx.moveTo(toX(0), toY(0));
  ctx.lineTo(toX(1), toY(1));
  ctx.stroke();
  ctx.setLineDash([]);

  // Data points + line
  if (points.length > 0) {
    // Line
    ctx.strokeStyle = ACCENT;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(toX(points[0].x), toY(points[0].y));
    for (let i = 1; i < points.length; i++) {
      ctx.lineTo(toX(points[i].x), toY(points[i].y));
    }
    ctx.stroke();

    // Dots
    for (const p of points) {
      ctx.beginPath();
      ctx.arc(toX(p.x), toY(p.y), 5, 0, Math.PI * 2);
      ctx.fillStyle = ACCENT;
      ctx.fill();
      ctx.strokeStyle = BG;
      ctx.lineWidth = 2;
      ctx.stroke();
    }
  }

  // Axis labels
  ctx.fillStyle = TEXT;
  ctx.font = '12px "JetBrains Mono", monospace';
  ctx.textAlign = 'center';

  for (let i = 0; i <= 10; i += 2) {
    const v = i / 10;
    ctx.fillText(`${i * 10}%`, toX(v), H - PAD.bottom + 20);
  }

  ctx.textAlign = 'right';
  for (let i = 0; i <= 10; i += 2) {
    const v = i / 10;
    ctx.fillText(`${i * 10}%`, PAD.left - 10, toY(v) + 4);
  }

  // Axis titles
  ctx.fillStyle = TEXT;
  ctx.font = '13px "Inter", sans-serif';
  ctx.textAlign = 'center';
  ctx.fillText('Predicted Probability', W / 2, H - 5);

  ctx.save();
  ctx.translate(15, H / 2);
  ctx.rotate(-Math.PI / 2);
  ctx.fillText('Actual Frequency', 0, 0);
  ctx.restore();

  // Title
  ctx.fillStyle = '#D1D5DB';
  ctx.font = '14px "Inter", sans-serif';
  ctx.textAlign = 'left';
  ctx.fillText('Calibration Curve', PAD.left, 20);
}
