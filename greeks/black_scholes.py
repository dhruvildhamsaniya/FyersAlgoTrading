"""
black_scholes.py — Python Black-Scholes pricing and Greeks engine.

Provides: BS price, IV (Newton-Raphson), delta, gamma, theta, vega.
Adapted from the reference C++ BlackScholes.h implementation.
Serves as fallback/validation for Fyers API-provided Greeks.
"""

import math
from scipy.stats import norm


# ======================================================================
# Core Functions
# ======================================================================

def cdf(x: float) -> float:
    """Standard normal cumulative distribution function."""
    return norm.cdf(x)


def pdf(x: float) -> float:
    """Standard normal probability density function."""
    return norm.pdf(x)


def _d1(S: float, K: float, T: float, r: float, sigma: float) -> float:
    """Calculate d1 in Black-Scholes formula."""
    if T <= 0 or sigma <= 0:
        return 0.0
    return (math.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * math.sqrt(T))


def _d2(S: float, K: float, T: float, r: float, sigma: float) -> float:
    """Calculate d2 in Black-Scholes formula."""
    if T <= 0 or sigma <= 0:
        return 0.0
    return _d1(S, K, T, r, sigma) - sigma * math.sqrt(T)


# ======================================================================
# Pricing
# ======================================================================

def bs_price(
    S: float, K: float, T: float, r: float, sigma: float, option_type: str = "CE"
) -> float:
    """
    Black-Scholes option price.

    Args:
        S: Spot price (underlying)
        K: Strike price
        T: Time to expiry in years (e.g., 7/365 = 0.0192)
        r: Risk-free rate (e.g., 0.07 for 7%)
        sigma: Volatility (e.g., 0.20 for 20%)
        option_type: "CE" for Call, "PE" for Put

    Returns:
        Theoretical option price
    """
    if T <= 0 or sigma <= 0 or S <= 0 or K <= 0:
        return max(0.0, (S - K) if option_type == "CE" else (K - S))

    d1 = _d1(S, K, T, r, sigma)
    d2 = _d2(S, K, T, r, sigma)

    if option_type == "CE":
        return S * cdf(d1) - K * math.exp(-r * T) * cdf(d2)
    else:  # PE
        return K * math.exp(-r * T) * cdf(-d2) - S * cdf(-d1)


# ======================================================================
# Greeks
# ======================================================================

def delta(
    S: float, K: float, T: float, r: float, sigma: float, option_type: str = "CE"
) -> float:
    """Option delta (sensitivity to underlying price)."""
    if T <= 0 or sigma <= 0:
        if option_type == "CE":
            return 1.0 if S > K else 0.0
        else:
            return -1.0 if S < K else 0.0

    d1 = _d1(S, K, T, r, sigma)
    if option_type == "CE":
        return cdf(d1)
    else:
        return cdf(d1) - 1.0


def gamma(S: float, K: float, T: float, r: float, sigma: float) -> float:
    """Option gamma (rate of change of delta)."""
    if T <= 0 or sigma <= 0 or S <= 0:
        return 0.0

    d1 = _d1(S, K, T, r, sigma)
    return pdf(d1) / (S * sigma * math.sqrt(T))


def theta(
    S: float, K: float, T: float, r: float, sigma: float, option_type: str = "CE"
) -> float:
    """Option theta (time decay per day)."""
    if T <= 0 or sigma <= 0:
        return 0.0

    d1 = _d1(S, K, T, r, sigma)
    d2 = _d2(S, K, T, r, sigma)

    common = -(S * pdf(d1) * sigma) / (2 * math.sqrt(T))

    if option_type == "CE":
        result = common - r * K * math.exp(-r * T) * cdf(d2)
    else:
        result = common + r * K * math.exp(-r * T) * cdf(-d2)

    # Convert to per-day
    return result / 365.0


def vega(S: float, K: float, T: float, r: float, sigma: float) -> float:
    """Option vega (sensitivity to volatility, per 1% change)."""
    if T <= 0 or sigma <= 0 or S <= 0:
        return 0.0

    d1 = _d1(S, K, T, r, sigma)
    return S * pdf(d1) * math.sqrt(T) / 100.0


# ======================================================================
# Implied Volatility
# ======================================================================

def implied_volatility(
    S: float,
    K: float,
    T: float,
    r: float,
    market_price: float,
    option_type: str = "CE",
    tol: float = 1e-5,
    max_iter: int = 100,
) -> float:
    """
    Calculate implied volatility using Newton-Raphson method.

    Args:
        S: Spot price
        K: Strike price
        T: Time to expiry (years)
        r: Risk-free rate
        market_price: Observed market price of the option
        option_type: "CE" or "PE"
        tol: Convergence tolerance
        max_iter: Maximum iterations

    Returns:
        Implied volatility (e.g., 0.20 for 20%)
    """
    if market_price <= 0 or T <= 0 or S <= 0 or K <= 0:
        return 0.0

    # Initial guess
    sigma = 0.25

    for _ in range(max_iter):
        price = bs_price(S, K, T, r, sigma, option_type)
        v = vega(S, K, T, r, sigma) * 100.0  # Undo the /100 in vega()

        if abs(v) < 1e-10:
            break

        diff = market_price - price
        if abs(diff) < tol:
            return sigma

        sigma += diff / v

        # Bound sigma
        if sigma <= 0.001:
            sigma = 0.001
        if sigma > 5.0:
            sigma = 5.0

    return sigma


# ======================================================================
# Convenience: All Greeks at once
# ======================================================================

def calculate_all_greeks(
    S: float, K: float, T: float, r: float, sigma: float, option_type: str = "CE"
) -> dict:
    """
    Calculate all Greeks for an option.

    Returns:
        dict with keys: price, delta, gamma, theta, vega, iv
    """
    return {
        "price": bs_price(S, K, T, r, sigma, option_type),
        "delta": delta(S, K, T, r, sigma, option_type),
        "gamma": gamma(S, K, T, r, sigma),
        "theta": theta(S, K, T, r, sigma, option_type),
        "vega": vega(S, K, T, r, sigma),
    }
