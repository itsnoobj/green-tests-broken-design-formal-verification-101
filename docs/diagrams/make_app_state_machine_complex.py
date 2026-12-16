"""Builds app-state-machine-complex.svg and .png (1600x900).

Run: python3 make_app_state_machine_complex.py
One big machine that grows left to right through the shop lifecycle (columns =
stages). Grey boxes are not modelled. One small blue box, Refund, is the part
modelled in this repo. Edges are routed in the gaps between columns and in the
channels between rows, so they never cross node text.
"""
import subprocess
from pathlib import Path

HERE = Path(__file__).parent
CW = 12.04          # width of one Menlo character at 20 px
NH = 34             # node height
GAP = 50            # gap between columns
ROW0, PITCH = 185, 92
DOT_X, X_START = 44, 88

STAGES = [
    ("Discover", ["Wishlist", "Product", "Search", "Visitor", "Browsing", "SoldOut", "Restock"]),
    ("Cart & Account", ["CodeExpired", "Coupon", "CartFilled", "CartEmpty", "LoggedOut", "LoggedIn", "Locked"]),
    ("Checkout", ["Checkout", "Address", "AddrChange", "Shipping", "PayPending", "PayFailed", "PayRetry"]),
    ("Payment & Risk", ["FraudHold", "FraudCheck", "3DSecure", "Authorised", "Paid", "Rejected", "PayTimeout"]),
    ("Fulfilment", ["BackOrder", "Reserved", "Packed", "SplitShip", "PartShipped", "Shipped", "Cancelled"]),
    ("Delivery", ["Redeliver", "NotHome", "Delivered", "OnTheVan", "Customs", "InTransit", "LostParcel"]),
    ("After-sale", ["Reviewed", "Loyalty", "ReturnAsk", "ReturnSent", "ReturnRecv", "Exchange", "Chargeback"]),
    ("Support", ["Support", "Disputed", "Escalated", "Complete", "Closed", "Refund", None]),
]

# geometry ---------------------------------------------------------------
colw = [round(max(len(n) for n in names if n) * CW + 20) for _, names in STAGES]
colw[-1] = 134      # fits the Refund box
colx0, x = [], X_START
for w in colw:
    colx0.append(x)
    x += w + GAP
colcx = [colx0[i] + colw[i] / 2 for i in range(len(colw))]

nodes = {}
for c, (_, names) in enumerate(STAGES):
    for r, n in enumerate(names):
        if n:
            nodes[n] = dict(c=c, r=r, cx=colcx[c], cy=ROW0 + r * PITCH, w=colw[c], h=50 if n == "Refund" else NH)

PORT_Y = [0, 9, -9, 13, -13]
PORT_X = [0, 14, -14, 26, -26]
LANES = [25, 13, 37, 6, 44, 19, 31]
_port_n, _lane_n, _chan_n = {}, {}, {}
CHAN_OFF = [0, -9, 9, -18, 18, -24, 24]


def port(name, side):
    n = nodes[name]
    k = _port_n.get((name, side), 0)
    _port_n[(name, side)] = k + 1
    if side in "lr":
        return (n["cx"] + (n["w"] / 2 if side == "r" else -n["w"] / 2), n["cy"] + PORT_Y[k % 5])
    return (n["cx"] + PORT_X[k % 5], n["cy"] + (n["h"] / 2 if side == "b" else -n["h"] / 2))


def lane(g):
    """x of a vertical lane inside the gap right of column g."""
    k = _lane_n.get(g, 0)
    _lane_n[g] = k + 1
    left = colx0[g] + colw[g] if g >= 0 else DOT_X
    return left + LANES[k % len(LANES)]


def chan(k):
    i = _chan_n.get(k, 0)
    _chan_n[k] = i + 1
    return ROW0 + (k + 0.5) * PITCH + CHAN_OFF[i % len(CHAN_OFF)]


def P(p): return f"{p[0]:.1f},{p[1]:.1f}"


def rounded(points, r=9):
    pts = [points[0]]
    for p in points[1:]:
        if p != pts[-1]:
            pts.append(p)
    d = f"M{P(pts[0])}"
    for i in range(1, len(pts) - 1):
        p0, p1, p2 = pts[i - 1], pts[i], pts[i + 1]

        def toward(p, q):
            dx, dy = q[0] - p[0], q[1] - p[1]
            n = max(abs(dx), abs(dy))
            k = min(r, n / 2) / n
            return p[0] + dx * k, p[1] + dy * k
        d += f" L{P(toward(p1, p0))} Q{P(p1)} {P(toward(p1, p2))}"
    return d + f" L{P(pts[-1])}"


def route(a, b, side="r", d=46, ch=None):
    A, B = nodes[a], nodes[b]
    ca, ra, cb, rb = A["c"], A["r"], B["c"], B["r"]
    if ca == cb:
        if abs(ra - rb) == 1:
            s, e = (port(a, "b"), port(b, "t")) if rb > ra else (port(a, "t"), port(b, "b"))
            return f"M{P(s)} L{P(e)}"
        s, e = port(a, side), port(b, side)
        k = d if side == "r" else -d
        return f"M{P(s)} C{s[0] + k:.1f},{s[1]:.1f} {e[0] + k:.1f},{e[1]:.1f} {P(e)}"
    fwd = cb > ca
    if abs(cb - ca) == 1:
        s, e = (port(a, "r"), port(b, "l")) if fwd else (port(a, "l"), port(b, "r"))
        if abs(s[1] - e[1]) < 0.5:
            return f"M{P(s)} L{P(e)}"
        mx = (s[0] + e[0]) / 2
        return f"M{P(s)} C{mx:.1f},{s[1]:.1f} {mx:.1f},{e[1]:.1f} {P(e)}"
    if ch is None:
        ch = ra if rb >= ra else ra - 1
    cy = chan(ch)
    if fwd:
        s, e = port(a, "r"), port(b, "l")
        x1, x2 = lane(ca), lane(cb - 1)
    else:
        s, e = port(a, "l"), port(b, "r")
        x1, x2 = lane(ca - 1), lane(cb)
    return rounded([s, (x1, s[1]), (x1, cy), (x2, cy), (x2, e[1]), e])


grey, blue = [], []


def E(a, b, **kw): grey.append(route(a, b, **kw))
def B(a, b, **kw): blue.append(route(a, b, **kw))
def both(a, b, **kw): E(a, b, **kw); E(b, a, **kw)


# edges ------------------------------------------------------------------
# Discover
E("Visitor", "Browsing"); E("Visitor", "Search"); both("Search", "Product"); both("Product", "Wishlist")
both("Browsing", "SoldOut"); E("SoldOut", "Restock")
# Discover -> Cart & Account
E("Visitor", "CartEmpty"); E("Browsing", "CartEmpty"); E("Product", "CartFilled"); E("Wishlist", "CartFilled")
E("Restock", "CartFilled"); E("Visitor", "LoggedIn")
# Cart & Account
both("CartEmpty", "CartFilled"); both("CartFilled", "Coupon"); E("Coupon", "CodeExpired")
E("CodeExpired", "CartFilled", side="l"); E("LoggedOut", "CartEmpty")
both("LoggedOut", "LoggedIn"); E("LoggedIn", "Locked"); E("Locked", "LoggedOut", side="l")
# Cart & Account -> Checkout
E("CartFilled", "Checkout"); E("Coupon", "Checkout"); E("LoggedIn", "Shipping"); E("PayFailed", "CartFilled")
# Checkout
E("Checkout", "Address"); both("Address", "AddrChange"); both("AddrChange", "Shipping")
E("Address", "Shipping", side="r"); E("Shipping", "PayPending"); E("PayPending", "PayFailed")
E("PayFailed", "PayPending"); E("PayFailed", "PayRetry"); E("PayRetry", "PayPending", side="r")
# Checkout -> Payment & Risk
E("PayPending", "Authorised"); E("PayPending", "3DSecure"); E("PayPending", "PayTimeout")
E("PayFailed", "Rejected")
# Payment & Risk
E("3DSecure", "Authorised"); E("Authorised", "Paid"); E("3DSecure", "FraudCheck")
both("FraudCheck", "FraudHold"); E("PayTimeout", "Rejected"); E("PayTimeout", "PayFailed")
E("Rejected", "PayRetry")
# Payment & Risk -> Fulfilment
E("Paid", "Reserved"); E("FraudCheck", "Reserved")
# cancel from many states
E("PayPending", "Cancelled"); E("PayFailed", "Cancelled"); E("FraudHold", "Cancelled")
E("Rejected", "Cancelled"); E("Paid", "Cancelled"); E("Packed", "Cancelled", side="l")
# Fulfilment
both("Reserved", "BackOrder"); E("Reserved", "Packed"); E("Packed", "SplitShip")
E("SplitShip", "PartShipped"); E("PartShipped", "Shipped"); E("Packed", "Shipped", side="r")
# Fulfilment -> Delivery
E("PartShipped", "InTransit"); E("Shipped", "InTransit")
# Delivery
E("InTransit", "LostParcel"); both("InTransit", "Customs"); E("Customs", "OnTheVan")
E("InTransit", "OnTheVan", side="r"); E("OnTheVan", "Delivered"); E("OnTheVan", "NotHome", side="l")
both("NotHome", "Redeliver"); E("Redeliver", "Delivered", side="r"); E("Redeliver", "OnTheVan", side="l")
# Delivery -> After-sale
E("Delivered", "Reviewed"); E("Delivered", "Loyalty"); E("Delivered", "ReturnAsk"); E("Delivered", "Chargeback")
E("LostParcel", "Chargeback")
# After-sale
E("Reviewed", "Loyalty"); E("ReturnAsk", "ReturnSent"); E("ReturnSent", "ReturnRecv")
E("ReturnRecv", "Exchange"); E("Exchange", "ReturnSent", side="l"); E("Exchange", "Packed")
# After-sale -> Support
E("ReturnAsk", "Support"); E("ReturnRecv", "Complete"); E("Reviewed", "Complete"); E("Loyalty", "Complete")
E("Chargeback", "Disputed"); E("Delivered", "Complete")
# Support
both("Support", "Disputed"); E("Disputed", "Escalated"); E("Escalated", "Closed", side="l")
E("Complete", "Closed"); E("Cancelled", "Closed"); E("Complete", "ReturnAsk")
E("Refund", "Closed")

# the modelled part: a few muted arrows into one small box
for src in ["Paid", "Cancelled", "NotHome", "LostParcel", "ReturnRecv", "Chargeback"]:
    B(src, "Refund")

# svg --------------------------------------------------------------------
o = []
A = o.append
A('<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="900" viewBox="0 0 1600 900" '
  'font-family="Menlo, monospace" font-size="20">')
A('''<defs>
<linearGradient id="title" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#86e0a8"/><stop offset="1" stop-color="#7cc4f5"/></linearGradient>
<marker id="head" markerUnits="userSpaceOnUse" markerWidth="10" markerHeight="10" refX="10" refY="5" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#6f7a8d"/></marker>
<marker id="headb" markerUnits="userSpaceOnUse" markerWidth="13" markerHeight="13" refX="13" refY="6.5" orient="auto"><path d="M0,0 L13,6.5 L0,13 z" fill="#5f9bd6"/></marker>
<style>
.band{fill:#0d1018}
.stage{fill:#8792a6;font-size:20px;font-weight:bold}
.node{fill:#171b24;stroke:#6b7585;stroke-width:1.8}
.g{fill:#c3cbd9;font-size:20px}
.arr{stroke:#5b6577;stroke-width:1.5;fill:none;marker-end:url(#head)}
.arrb{stroke:#4f86bd;stroke-width:2.6;fill:none;marker-end:url(#headb)}
.t{fill:#e8e6df}
</style></defs>''')
A('<rect width="1600" height="900" fill="#0a0c14"/>')
A('<text x="40" y="56" font-size="42" font-weight="bold" fill="url(#title)">From One Refund To A Whole Application</text>')

for c, (label, _) in enumerate(STAGES):
    A(f'<rect class="band" x="{colx0[c] - 24}" y="92" width="{colw[c] + 48}" height="698" rx="14"/>')
    A(f'<text class="stage" x="{colcx[c]:.1f}" y="120" text-anchor="middle">{label.replace("&", "&amp;")}</text>')

for d in grey:
    A(f'<path class="arr" d="{d}"/>')
for d in blue:
    A(f'<path class="arrb" d="{d}"/>')

for name, n in nodes.items():
    x0, y0 = n["cx"] - n["w"] / 2, n["cy"] - n["h"] / 2
    if name == "Refund":
        A(f'<rect x="{x0 - 2:.1f}" y="{y0 - 2:.1f}" width="{n["w"] + 4}" height="{n["h"] + 4}" rx="12" fill="none" stroke="#7cc4fa" stroke-opacity="0.3" stroke-width="12"/>')
        A(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{n["w"]}" height="{n["h"]}" rx="10" fill="#16304a" stroke="#7cc4f5" stroke-width="4"/>')
        A(f'<text x="{n["cx"]:.1f}" y="{n["cy"] + 9:.1f}" text-anchor="middle" font-size="26" font-weight="bold" fill="#e6f2ff">Refund</text>')
        A(f'<text x="{n["cx"]:.1f}" y="{n["cy"] + 52:.1f}" text-anchor="middle" fill="#7cc4fa">modelled in</text>')
        A(f'<text x="{n["cx"]:.1f}" y="{n["cy"] + 75:.1f}" text-anchor="middle" fill="#7cc4fa">this repo</text>')
        continue
    A(f'<rect class="node" x="{x0:.1f}" y="{y0:.1f}" width="{n["w"]}" height="{n["h"]}" rx="8"/>')
    A(f'<text class="g" x="{n["cx"]:.1f}" y="{n["cy"] + 7:.1f}" text-anchor="middle">{name}</text>')

# initial state: filled dot into Visitor
v = nodes["Visitor"]
A(f'<path class="arr" d="M{DOT_X + 11},{v["cy"]} L{v["cx"] - v["w"] / 2:.1f},{v["cy"]}"/>')
A(f'<circle cx="{DOT_X}" cy="{v["cy"]}" r="11" fill="#c3cbd9"/>')

# legend + footer
A('<rect class="node" x="40" y="808" width="40" height="24" rx="6"/>')
A('<text x="94" y="827" fill="#9aa5b8">not modelled</text>')
A('<rect x="330" y="808" width="40" height="24" rx="6" fill="#16304a" stroke="#7cc4f5" stroke-width="4"/>')
A('<text x="384" y="827" fill="#9aa5b8">modelled in this repo</text>')
A('<text class="t" x="40" y="872" font-size="26">Every box is a state. Every arrow is a step.</text>')
A('</svg>')

svg = HERE / "app-state-machine-complex.svg"
svg.write_text("\n".join(o) + "\n")
subprocess.run(["rsvg-convert", "-w", "1600", "-h", "900", str(svg), "-o", str(svg.with_suffix(".png"))], check=True)
print("grey nodes:", len(nodes) - 1, "| edges:", len(grey) + len(blue), "| right edge:", colx0[-1] + colw[-1])
