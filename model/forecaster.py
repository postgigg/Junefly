"""
TimesFM model wrapper: load, compile, infer with error handling.
"""

import logging
import sys
import os

import numpy as np

# Add parent timesfm repo src/ to path so we can import the model
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

import timesfm
from config.settings import MODEL_ID, MODEL_MAX_CONTEXT, MODEL_MAX_HORIZON, MODEL_DEVICE

logger = logging.getLogger(__name__)

_model = None
_compiled_mode = None  # "baseline" or "xreg"


def _get_device():
    """Determine inference device."""
    if MODEL_DEVICE != "auto":
        return MODEL_DEVICE
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except ImportError:
        return "cpu"


def load_model():
    """Load TimesFM model (cached singleton)."""
    global _model
    if _model is not None:
        return _model

    logger.info(f"Loading TimesFM model: {MODEL_ID}")
    try:
        _model = timesfm.TimesFM_2p5_200M_torch.from_pretrained(MODEL_ID)
        logger.info("Model loaded successfully")
    except ConnectionError:
        logger.warning("HuggingFace Hub unreachable, trying local cache")
        _model = timesfm.TimesFM_2p5_200M_torch.from_pretrained(
            MODEL_ID, local_files_only=True
        )
    return _model


def _compile(mode: str):
    """Compile model for given mode if not already compiled."""
    global _compiled_mode
    if _compiled_mode == mode:
        return

    model = load_model()
    return_backcast = mode == "xreg"

    try:
        import torch
        torch.set_float32_matmul_precision("high")
    except ImportError:
        pass

    model.compile(timesfm.ForecastConfig(
        max_context=MODEL_MAX_CONTEXT,
        max_horizon=MODEL_MAX_HORIZON,
        normalize_inputs=True,
        use_continuous_quantile_head=True,
        force_flip_invariance=True,
        fix_quantile_crossing=True,
        infer_is_positive=True,
        return_backcast=return_backcast,
    ))
    _compiled_mode = mode
    logger.info(f"Model compiled in '{mode}' mode")


def forecast_baseline(inputs: list[np.ndarray], horizon: int) -> tuple[np.ndarray, np.ndarray]:
    """Run baseline forecast (no covariates).
    Returns (point_forecasts, quantile_forecasts).
    point_forecasts: shape (n_series, horizon)
    quantile_forecasts: shape (n_series, horizon, 10) -- [mean, q10, q20, ..., q90]
    """
    _compile("baseline")
    model = load_model()

    try:
        point, quant = model.forecast(horizon=horizon, inputs=inputs)
        # Validate outputs
        if np.isnan(point).any():
            logger.warning("NaN in baseline point forecast, retrying with normalization")
            point, quant = model.forecast(horizon=horizon, inputs=inputs)
        return point, quant
    except RuntimeError as e:
        if "out of memory" in str(e).lower():
            logger.error("GPU OOM during baseline forecast, falling back to CPU")
            try:
                import torch
                torch.cuda.empty_cache()
            except Exception:
                pass
            point, quant = model.forecast(horizon=horizon, inputs=inputs)
            return point, quant
        raise


def forecast_with_covariates(
    inputs: list,
    dynamic_numerical: dict[str, list],
    horizon: int,
    static_categorical: dict[str, list] | None = None,
    ridge: float = 1.0,
) -> tuple[list[np.ndarray], list[np.ndarray]]:
    """Run covariate-enhanced forecast.
    Returns (point_forecasts, quantile_forecasts) as lists of arrays per series.
    """
    _compile("xreg")
    model = load_model()

    try:
        point, quant = model.forecast_with_covariates(
            inputs=inputs,
            dynamic_numerical_covariates=dynamic_numerical,
            static_categorical_covariates=static_categorical or {},
            xreg_mode="timesfm + xreg",
            normalize_xreg_target_per_input=True,
            ridge=ridge,
            force_on_cpu=True,
        )
        return point, quant
    except RuntimeError as e:
        if "out of memory" in str(e).lower():
            logger.error("GPU OOM during xreg forecast, clearing cache and retrying")
            try:
                import torch
                torch.cuda.empty_cache()
            except Exception:
                pass
            point, quant = model.forecast_with_covariates(
                inputs=inputs,
                dynamic_numerical_covariates=dynamic_numerical,
                static_categorical_covariates=static_categorical or {},
                xreg_mode="timesfm + xreg",
                normalize_xreg_target_per_input=True,
                ridge=ridge,
                force_on_cpu=True,
            )
            return point, quant
        raise
