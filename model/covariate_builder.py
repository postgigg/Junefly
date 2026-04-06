"""
Build covariate arrays from raw aligned data for TimesFM inference.
"""

import logging

import numpy as np

from config.contracts import CONTRACTS

logger = logging.getLogger(__name__)


def extend_covariate(arr: np.ndarray, horizon: int) -> list[float]:
    """Extend array by forward-filling last value for horizon steps."""
    return np.concatenate([arr, np.full(horizon, arr[-1])]).tolist()


def build_covariates_for_contract(
    contract_data: dict,
    horizon: int,
) -> dict[str, list]:
    """
    Build dynamic_numerical_covariates dict for a single contract.

    contract_data comes from pipeline.build_contract_data() and has:
      - primary: np.ndarray of the target series
      - covariates: dict of {name: np.ndarray}

    Returns dict suitable for model.forecast_with_covariates().
    """
    covariates = contract_data.get("covariates", {})

    dynamic_numerical = {}
    for cov_name, cov_arr in covariates.items():
        extended = extend_covariate(cov_arr, horizon)
        dynamic_numerical[cov_name] = [extended]

    logger.info(
        f"Built covariates for {contract_data['contract_id']}: "
        f"{list(dynamic_numerical.keys())} (horizon={horizon})"
    )
    return dynamic_numerical


def get_covariate_snapshot(contract_data: dict) -> dict[str, float]:
    """Get latest covariate values for display (e.g., VIX: 23.4)."""
    snapshot = {}
    for cov_name, cov_arr in contract_data.get("covariates", {}).items():
        snapshot[cov_name] = round(float(cov_arr[-1]), 2)
    return snapshot
