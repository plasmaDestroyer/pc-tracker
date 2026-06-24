"""Per-product price metrics over the daily series: averages, all-time-low, z-score, trend.

The daily series = cheapest in-stock price per product per day (across retailers)."""
import statistics
from datetime import date, timedelta


def daily_series(con, product_id):
    """-> sorted list of (day:str 'YYYY-MM-DD', price:float), cheapest in-stock per day."""
    rows = con.execute(
        "SELECT substr(ts,1,10) AS day, min(price) FROM price_points "
        "WHERE product_id=? AND in_stock=1 AND price>0 GROUP BY day ORDER BY day",
        (product_id,),
    ).fetchall()
    return [(d, p) for d, p in rows]


def _window_mean(series, days, today):
    cutoff = (today - timedelta(days=days)).isoformat()
    vals = [p for d, p in series if d >= cutoff]
    return round(statistics.fmean(vals), 2) if vals else None


def metrics(con, product_id):
    """Compute the metric bundle for one product, or None if no in-stock history."""
    series = daily_series(con, product_id)
    if not series:
        return None
    prices = [p for _, p in series]
    cur = prices[-1]
    today = date.fromisoformat(series[-1][0])
    ma7, ma30, ma90 = (_window_mean(series, n, today) for n in (7, 30, 90))
    mean = statistics.fmean(prices)
    std = statistics.pstdev(prices) if len(prices) > 1 else 0.0
    z = round((cur - mean) / std, 2) if std else 0.0
    trend = round((cur - ma7) / ma7 * 100, 1) if ma7 else 0.0
    return {
        "current": cur,
        "ma7": ma7,
        "ma30": ma30,
        "ma90": ma90,
        "all_time_low": min(prices),
        "mean": round(mean, 2),
        "z_score": z,
        "trend_pct": trend,
        "n_days": len(series),
    }


def all_metrics(con):
    """-> {product_name: metrics} for every product that has history."""
    out = {}
    for pid, name in con.execute("SELECT id, name FROM products ORDER BY category, name"):
        m = metrics(con, pid)
        if m:
            out[name] = m
    return out
