"""
Contract definitions for prediction market signals.
Each contract defines: ticker, name, price levels, horizons, covariates.
"""

CONTRACTS = {
    "WTIOIL": {
        "ticker": "CL=F",
        "name": "WTI Crude Oil",
        "levels": lambda current: [round(current + d) for d in range(-6, 7)],
        "horizons": [1, 5, 10, 20],
        "horizon_labels": {1: "Tomorrow", 5: "1 Week", 10: "2 Weeks", 20: "1 Month"},
        "covariates": {
            "dynamic_numerical": {
                "vix": "^VIX",
                "dxy": "DX-Y.NYB",
                "sp500": "^GSPC",
                "gold": "GC=F",
                "treasury_10y": "^TNX",
                "nat_gas": "NG=F",
            },
        },
        "asset_class": "commodity",
        "can_be_negative": False,
        "max_daily_move_pct": 15.0,
        "platform": "kalshi",
        "description": "ICE front-month WTI crude oil settlement price",
    },
    "SPX": {
        "ticker": "^GSPC",
        "name": "S&P 500",
        "levels": lambda current: [round(current + d * 50) for d in range(-4, 5)],
        "horizons": [1, 5, 10, 20],
        "horizon_labels": {1: "Tomorrow", 5: "1 Week", 10: "2 Weeks", 20: "1 Month"},
        "covariates": {
            "dynamic_numerical": {
                "vix": "^VIX",
                "treasury_10y": "^TNX",
                "dxy": "DX-Y.NYB",
                "gold": "GC=F",
                "oil": "CL=F",
            },
        },
        "asset_class": "equity_index",
        "can_be_negative": False,
        "max_daily_move_pct": 10.0,
        "platform": "kalshi",
        "description": "S&P 500 index closing value",
    },
    "GOLD": {
        "ticker": "GC=F",
        "name": "Gold",
        "levels": lambda current: [round(current + d * 25) for d in range(-4, 5)],
        "horizons": [1, 5, 10, 20],
        "horizon_labels": {1: "Tomorrow", 5: "1 Week", 10: "2 Weeks", 20: "1 Month"},
        "covariates": {
            "dynamic_numerical": {
                "vix": "^VIX",
                "dxy": "DX-Y.NYB",
                "sp500": "^GSPC",
                "treasury_10y": "^TNX",
                "oil": "CL=F",
            },
        },
        "asset_class": "commodity",
        "can_be_negative": False,
        "max_daily_move_pct": 8.0,
        "platform": "kalshi",
        "description": "COMEX gold futures settlement price",
    },
    "NATGAS": {
        "ticker": "NG=F",
        "name": "Natural Gas",
        "levels": lambda current: [round(current + d * 0.25, 2) for d in range(-4, 5)],
        "horizons": [1, 5, 10, 20],
        "horizon_labels": {1: "Tomorrow", 5: "1 Week", 10: "2 Weeks", 20: "1 Month"},
        "covariates": {
            "dynamic_numerical": {
                "vix": "^VIX",
                "oil": "CL=F",
                "sp500": "^GSPC",
                "dxy": "DX-Y.NYB",
            },
        },
        "asset_class": "commodity",
        "can_be_negative": False,
        "max_daily_move_pct": 20.0,
        "platform": "kalshi",
        "description": "Henry Hub natural gas futures settlement price",
    },
    "SILVER": {
        "ticker": "SI=F",
        "name": "Silver",
        "levels": lambda current: [round(current + d * 0.50, 2) for d in range(-4, 5)],
        "horizons": [1, 5, 10, 20],
        "horizon_labels": {1: "Tomorrow", 5: "1 Week", 10: "2 Weeks", 20: "1 Month"},
        "covariates": {
            "dynamic_numerical": {
                "vix": "^VIX",
                "dxy": "DX-Y.NYB",
                "sp500": "^GSPC",
                "gold": "GC=F",
                "treasury_10y": "^TNX",
                "oil": "CL=F",
            },
        },
        "asset_class": "commodity",
        "can_be_negative": False,
        "max_daily_move_pct": 12.0,
        "platform": "kalshi",
        "description": "COMEX silver futures settlement price",
    },
}


def get_all_tickers():
    """Return all unique tickers needed for data download."""
    tickers = set()
    for contract in CONTRACTS.values():
        tickers.add(contract["ticker"])
        for source_ticker in contract["covariates"].get("dynamic_numerical", {}).values():
            tickers.add(source_ticker)
    return sorted(tickers)


def get_contract_ids():
    """Return list of contract IDs."""
    return list(CONTRACTS.keys())
