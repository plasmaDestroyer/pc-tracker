"""Buy/wait heuristics + de-duplicated notifications (Telegram via Bot API, email via SMTP).

Senders are stdlib-only. Default is dry-run (print); real sends need credentials in env:
  PCTRACKER_TG_TOKEN, PCTRACKER_TG_CHAT          (Telegram)
  PCTRACKER_SMTP_HOST/USER/PASS, PCTRACKER_EMAIL_TO  (email)
Thresholds live in THRESHOLDS and are tunable per deployment."""
import os
import smtplib
import urllib.parse
import urllib.request
from datetime import date
from email.message import EmailMessage

from . import analytics, classes, net, solver
from .builds import load_builds

THRESHOLDS = {"buy_below_avg": 0.90, "wait_above_avg": 1.10, "wait_z": 1.5, "cooldown_days": 3}


# ---- heuristics (pure; unit-tested) ----

def classify(m, th=THRESHOLDS):
    """Decide BUY / WAIT / None for one product's metric bundle."""
    cur = m["current"]
    avg = m["ma30"] or m["ma7"] or m["mean"]
    if cur <= m["all_time_low"]:
        return "BUY", "all-time low"
    if avg and cur < avg * th["buy_below_avg"]:
        return "BUY", f"{(1 - cur / avg) * 100:.0f}% below 30d avg"
    if m["z_score"] > th["wait_z"] or (avg and cur > avg * th["wait_above_avg"]):
        return "WAIT", f"{(cur / avg - 1) * 100:.0f}% above 30d avg" if avg else "trending up"
    return None, ""


def _cheapest_retailer(con, name):
    row = con.execute(
        "SELECT r.name FROM price_points pp JOIN retailers r ON r.id=pp.retailer_id "
        "JOIN products p ON p.id=pp.product_id WHERE p.name=? AND pp.in_stock=1 "
        "ORDER BY pp.ts DESC, pp.price ASC LIMIT 1", (name,)).fetchone()
    return row[0] if row else "?"


def evaluate(con):
    """-> list of alert dicts {item_type, item_id, type, price, text} for products + builds."""
    out = []
    for name, m in analytics.all_metrics(con).items():
        kind, why = classify(m)
        if not kind:
            continue
        emoji = "🚨" if kind == "BUY" else "⚠️"
        verb = "Deal" if kind == "BUY" else "Price up"
        out.append({
            "item_type": "product", "item_id": name, "type": kind, "price": m["current"],
            "text": f"{emoji} {verb}: {name} — ₹{m['current']:,.0f} at "
                    f"{_cheapest_retailer(con, name)} ({why}).",
        })
    cls = classes.load_classes()
    for name, build in load_builds().items():
        r = solver.solve(con, build, cls)
        if r["status"] == "BUY":
            dg = f" ({len(r['downgraded'])} downgraded)" if r["downgraded"] else ""
            out.append({
                "item_type": "build", "item_id": name, "type": "BUY", "price": r["total"],
                "text": f"🌟 Build: \"{name}\" ₹{r['total']:,.0f} ≤ target "
                        f"₹{build['target']:,.0f}{dg}.",
            })
    return out


# ---- de-duplication ----

def should_send(con, a, today, cooldown=THRESHOLDS["cooldown_days"]):
    """Send if new, if the signal flipped, if it's a better BUY price, or cooldown elapsed."""
    row = con.execute(
        "SELECT alert_type, price, last_sent FROM alerts WHERE item_type=? AND item_id=?",
        (a["item_type"], a["item_id"])).fetchone()
    if not row:
        return True
    prev_type, prev_price, prev_sent = row
    if prev_type != a["type"]:
        return True
    if a["type"] == "BUY" and a["price"] < prev_price:
        return True
    return (today - date.fromisoformat(prev_sent[:10])).days >= cooldown


def _record(con, a, today):
    con.execute(
        "INSERT INTO alerts(item_type,item_id,alert_type,price,last_sent) VALUES(?,?,?,?,?) "
        "ON CONFLICT(item_type,item_id,alert_type) DO UPDATE SET "
        "price=excluded.price, last_sent=excluded.last_sent",
        (a["item_type"], a["item_id"], a["type"], a["price"], today.isoformat()))


# ---- senders (stdlib) ----

def _config():
    e = os.environ.get
    return {"tg_token": e("PCTRACKER_TG_TOKEN"), "tg_chat": e("PCTRACKER_TG_CHAT"),
            "smtp_host": e("PCTRACKER_SMTP_HOST"), "smtp_user": e("PCTRACKER_SMTP_USER"),
            "smtp_pass": e("PCTRACKER_SMTP_PASS"), "email_to": e("PCTRACKER_EMAIL_TO")}


def send_telegram(text, token, chat):
    # plain text (no parse_mode): product names contain _ * [ ] which break Markdown -> 400
    data = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage", data=data,
        headers={"User-Agent": net.UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status == 200


def send_email(text, cfg):
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = "pc-tracker alert", cfg["smtp_user"], cfg["email_to"]
    msg.set_content(text)
    with smtplib.SMTP(cfg["smtp_host"], timeout=30) as s:
        s.starttls()
        s.login(cfg["smtp_user"], cfg["smtp_pass"])
        s.send_message(msg)


def notify(con, send=False):
    """Evaluate, de-dup, then send (or print in dry-run). Returns count actually emitted."""
    cfg, today, emitted = _config(), date.today(), 0
    have_tg = send and cfg["tg_token"] and cfg["tg_chat"]
    have_email = send and cfg["smtp_host"] and cfg["email_to"]
    if send and not (have_tg or have_email):
        print("  (no credentials set — dry-run)")
    for a in evaluate(con):
        if not should_send(con, a, today):
            continue
        if have_tg:
            send_telegram(a["text"], cfg["tg_token"], cfg["tg_chat"])
        if have_email:
            send_email(a["text"], cfg)
        if not (have_tg or have_email):
            print("  " + a["text"])
        _record(con, a, today)
        emitted += 1
    con.commit()
    print(f"{emitted} alert(s) {'sent' if (have_tg or have_email) else '(dry-run)'}")
    return emitted
