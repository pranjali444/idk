"""WattWise calculations: pure pandas and NumPy, no Streamlit code."""
import numpy as np
import pandas as pd


def clean_slabs(slabs):
    """Sort slabs by limit. A blank limit means 'no upper limit'."""
    s = slabs.dropna(subset=["rate"]).copy()
    s["upto"] = s["upto"].astype(float).fillna(np.inf)
    s = s.sort_values("upto").reset_index(drop=True)
    if s.empty:
        raise ValueError("Add at least one slab with a rate.")
    s.loc[s.index[-1], "upto"] = np.inf  # the last slab covers everything above
    return s


def bill_amount(units, slabs, telescopic=True, fixed=0.0, tax_pct=0.0):
    """Bill in rupees.
    telescopic=True  : each slab's rate applies only to the units inside it.
    telescopic=False : all units are charged at the rate of the slab reached.
    """
    s = clean_slabs(slabs)
    upper = s["upto"].to_numpy(dtype=float)
    rate = s["rate"].to_numpy(dtype=float)
    if telescopic:
        lower = np.concatenate(([0.0], upper[:-1]))
        in_slab = np.clip(units - lower, 0, upper - lower)
        energy = float(np.sum(in_slab * rate))
    else:
        energy = float(units * rate[np.searchsorted(upper, units)])
    return round((energy + fixed) * (1 + tax_pct / 100), 2)


def prepare_readings(readings):
    """Sorted readings with day number, units used and units per day."""
    r = readings.dropna().copy()
    r["date"] = pd.to_datetime(r["date"])
    r["reading"] = r["reading"].astype(float)
    r = r.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
    if len(r) < 2:
        raise ValueError("Enter at least two readings on different dates.")
    if (r["reading"].diff() < 0).any():
        raise ValueError("A meter reading is lower than an earlier one. Please check it.")
    r["day"] = (r["date"] - r["date"].iloc[0]).dt.days
    r["used"] = r["reading"] - r["reading"].iloc[0]
    r["units_per_day"] = r["reading"].diff() / r["day"].diff()
    return r


def forecast(readings, cycle_days=30):
    """Fit a straight line to the readings and project to the end of the cycle.
    The first reading is treated as the start of the billing cycle.
    """
    r = prepare_readings(readings)
    rate = max(float(np.polyfit(r["day"], r["used"], 1)[0]), 0.0)
    used = float(r["used"].iloc[-1])
    elapsed = int(r["day"].iloc[-1])
    remaining = max(cycle_days - elapsed, 0)
    return {"data": r, "rate": rate, "used": used, "elapsed": elapsed,
            "remaining": remaining, "projected": used + rate * remaining}


def slab_alert(f, slabs):
    """Next limit not yet crossed, when it will be crossed, and the cut needed."""
    s = clean_slabs(slabs)
    ahead = s["upto"][(s["upto"] >= f["used"]) & np.isfinite(s["upto"])]
    if ahead.empty:
        return None
    limit = float(ahead.iloc[0])
    will_cross = f["projected"] > limit
    days = int((limit - f["used"]) // f["rate"]) + 1 if will_cross else None
    cut = (f["projected"] - limit) / f["remaining"] if will_cross else 0.0
    return {"limit": limit, "will_cross": will_cross, "days": days, "cut_per_day": cut}


def appliance_usage(appliances, days=30):
    """units (kWh) = watts x hours per day x quantity x days / 1000"""
    a = appliances.dropna().copy()
    a = a[a["appliance"].astype(str).str.strip() != ""]
    a["units"] = a["watts"] * a["hours"].clip(0, 24) * a["quantity"] * days / 1000
    total = a["units"].sum()
    a["share_pct"] = (a["units"] / total * 100) if total else 0.0
    return a.sort_values("units", ascending=False).reset_index(drop=True)
