"""
Model health checks: loaded status, GPU availability, inference latency.
"""

import logging
import time

import numpy as np

logger = logging.getLogger(__name__)


def check_model_health() -> dict:
    """Run model health checks. Returns status dict."""
    status = {
        "model_loaded": False,
        "gpu_available": False,
        "gpu_name": None,
        "inference_latency_ms": None,
        "healthy": False,
    }

    # Check GPU
    try:
        import torch
        status["gpu_available"] = torch.cuda.is_available()
        if status["gpu_available"]:
            status["gpu_name"] = torch.cuda.get_device_name(0)
    except ImportError:
        pass

    # Check model loaded
    try:
        from model.forecaster import _model
        status["model_loaded"] = _model is not None
    except ImportError:
        pass

    # Quick inference test if model is loaded
    if status["model_loaded"]:
        try:
            from model.forecaster import forecast_baseline
            test_input = [np.random.randn(100).cumsum() + 100]
            start = time.time()
            forecast_baseline(test_input, horizon=5)
            status["inference_latency_ms"] = round((time.time() - start) * 1000, 1)
        except Exception as e:
            logger.error(f"Inference health check failed: {e}")

    status["healthy"] = status["model_loaded"]
    return status
