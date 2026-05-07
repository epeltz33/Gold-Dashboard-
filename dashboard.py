"""Metals & Dollar Dashboard — Streamlit app.

Tracks Gold (GC=F), Silver (SI=F), the US Dollar Index (DX-Y.NYB), and
GDX (VanEck Gold Miners ETF) with a special premarket-aware card.

Run:
    pip install -r requirements.txt
    streamlit run dashboard.py
"""

from __future__ import annotations

import math
from datetime import datetime, time
from typing import Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf
from streamlit_autorefresh import st_autorefresh

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover - py<3.9 fallback
    from pytz import timezone as ZoneInfo  # type: ignore

NY_TZ = ZoneInfo("America/New_York")

ASSETS = [
    {"symbol": "GC=F",     "name": "Gold Futures",    "unit": "$/oz", "icon": "🪙"},
    {"symbol": "SI=F",     "name": "Silver Futures",  "unit": "$/oz", "icon": "⚪"},
    {"symbol": "DX-Y.NYB", "name": "US Dollar Index", "unit": "",     "icon": "💵"},
]
GDX = {"symbol": "GDX", "name": "VanEck Gold Miners ETF", "unit": "$", "icon": "⛏️"}

# (label, period, interval, prepost)
TIMEFRAMES = [
    ("Intraday", "1d",  "1m",  True),
    ("5D",       "5d",  "15m", False),
    ("1M",       "1mo", "1h",  False),
    ("6M",       "6mo", "1d",  False),
]


# ---------------- page config + CSS ----------------
st.set_page_config(
    page_title="Metals & Dollar Dashboard",
    page_icon="🪙",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def inject_css() -> None:
    st.markdown(
        """
        <style>
        .block-container {padding-top: 1.2rem; padding-bottom: 2rem; max-width: 1400px;}
        #MainMenu, footer, header [data-testid="stToolbar"] {visibility: hidden;}

        .gd-header {
            display: flex; align-items: center; justify-content: space-between;
            gap: 1rem; flex-wrap: wrap;
            padding: 0.4rem 0 1rem 0;
            border-bottom: 1px solid #1f2733;
            margin-bottom: 1.4rem;
        }
        .gd-title { font-size: 1.6rem; font-weight: 700; letter-spacing: -0.01em; color:#fafafa;}
        .gd-title .accent { color: #d4af37; }
        .gd-header-right { display: flex; align-items: center; gap: .9rem; flex-wrap: wrap;}
        .gd-clock {
            font-variant-numeric: tabular-nums;
            color: #cbd5e1; font-weight: 500; font-size: 0.95rem;
        }
        .gd-clock .label { color: #64748b; margin-right: .35rem; font-size: .8rem;
            text-transform: uppercase; letter-spacing: .08em; }

        .gd-badge {
            display: inline-flex; align-items: center; gap: .45rem;
            padding: .35rem .7rem; border-radius: 999px;
            font-size: .78rem; font-weight: 600;
            text-transform: uppercase; letter-spacing: .08em;
            border: 1px solid transparent;
        }
        .gd-badge .dot { width: 8px; height: 8px; border-radius: 50%; }
        .gd-badge.open    { background: rgba(34,197,94,.10);  color: #22c55e; border-color: rgba(34,197,94,.35);}
        .gd-badge.open    .dot { background:#22c55e; box-shadow:0 0 8px #22c55e;}
        .gd-badge.pre,
        .gd-badge.after   { background: rgba(245,158,11,.10); color: #f59e0b; border-color: rgba(245,158,11,.35);}
        .gd-badge.pre   .dot,
        .gd-badge.after .dot { background:#f59e0b; }
        .gd-badge.closed  { background: rgba(148,163,184,.10);color: #94a3b8; border-color: rgba(148,163,184,.30);}
        .gd-badge.closed  .dot { background:#94a3b8; }

        .gd-card {
            background: #141821;
            border: 1px solid #1f2733;
            border-radius: 14px;
            padding: 1.1rem 1.2rem;
            box-shadow: 0 1px 0 rgba(255,255,255,0.02), 0 8px 24px rgba(0,0,0,0.25);
            height: 100%;
        }
        .gd-card .head {
            display:flex; align-items:center; justify-content:space-between;
            margin-bottom: .55rem;
        }
        .gd-card .name {
            color:#e6e6e6; font-weight:600; font-size:.95rem;
            display:flex; align-items:center; gap:.5rem;
        }
        .gd-card .symbol {
            color:#64748b; font-size:.72rem; letter-spacing:.12em;
            text-transform:uppercase;
        }
        .gd-card .price {
            font-size: 2.6rem; font-weight: 700; line-height:1.05;
            font-variant-numeric: tabular-nums;
            color:#fafafa; letter-spacing:-0.02em;
        }
        .gd-card .price .unit { font-size:.95rem; color:#64748b; margin-left:.4rem; font-weight:500;}
        .gd-card .delta {
            margin-top:.55rem;
            display:flex; align-items:center; gap:.6rem; flex-wrap:wrap;
            font-variant-numeric: tabular-nums;
            font-weight: 600; font-size:1rem;
        }
        .gd-card .delta .pill {
            padding:.2rem .55rem; border-radius:8px; font-size:.85rem;
        }
        .gd-card.up    .delta { color:#22c55e; }
        .gd-card.up    .delta .pill { background: rgba(34,197,94,.12); }
        .gd-card.down  .delta { color:#ef4444; }
        .gd-card.down  .delta .pill { background: rgba(239,68,68,.12); }
        .gd-card.flat  .delta { color:#94a3b8; }
        .gd-card.flat  .delta .pill { background: rgba(148,163,184,.10); }

        .gd-card.gdx { border-color: rgba(212,175,55,.45);
            background: linear-gradient(180deg, #161a24 0%, #141821 100%); }
        .gd-card.gdx .name { color:#d4af37; }
        .gd-pre-banner {
            display:inline-flex; align-items:center; gap:.4rem;
            background: rgba(245,158,11,.12); color:#f59e0b;
            border: 1px solid rgba(245,158,11,.35);
            padding:.25rem .55rem; border-radius:6px;
            font-size:.7rem; font-weight:700; letter-spacing:.12em;
            text-transform:uppercase; margin-bottom:.55rem;
        }
        .gd-pre-banner .dot { width:7px; height:7px; border-radius:50%;
            background:#f59e0b; box-shadow:0 0 8px #f59e0b; }
        .gd-card .secondary {
            color:#94a3b8; font-size:.82rem; margin-top:.35rem;
            font-variant-numeric: tabular-nums;
        }
        .gd-card .secondary .lbl { color:#64748b; text-transform:uppercase;
            letter-spacing:.08em; font-size:.7rem; margin-right:.3rem;}

        .gd-section-title {
            display:flex; align-items:center; gap:.5rem;
            font-size:1.05rem; font-weight:600; color:#e6e6e6;
            margin: 1.6rem 0 .6rem 0;
        }
        .gd-section-title .sym {
            color:#64748b; font-size:.72rem; letter-spacing:.12em;
            text-transform:uppercase;
        }
        .gd-foot {
            margin-top: 2rem; padding-top: 1rem;
            border-top: 1px solid #1f2733;
            color:#64748b; font-size:.78rem;
            display:flex; justify-content:space-between; flex-wrap:wrap; gap:.5rem;
        }

        .stTabs [data-baseweb="tab-list"] { gap: .35rem; }
        .stTabs [data-baseweb="tab"] {
            background:#141821; border-radius:8px;
            padding: .35rem .85rem; border:1px solid #1f2733;
        }
        .stTabs [aria-selected="true"] {
            background:#1c2230 !important; color:#d4af37 !important;
            border-color:#2b364a !important;
        }

        @media (max-width: 640px) {
            .block-container {padding-left:.6rem; padding-right:.6rem;}
            .gd-title { font-size: 1.25rem; }
            .gd-card { padding: .9rem .95rem; }
            .gd-card .price { font-size: 2rem; }
            .gd-card .delta { font-size: .9rem; }
            .gd-header { padding-bottom: .6rem; margin-bottom: 1rem; }
            .gd-clock { font-size: .82rem; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


inject_css()
st_autorefresh(interval=60_000, key="gd_tick")


# ---------------- helpers ----------------
def ny_now() -> datetime:
    return datetime.now(NY_TZ)


def market_status(now: Optional[datetime] = None) -> tuple[str, str]:
    """NYSE regular hours; holidays not handled. Returns (state, label)."""
    now = now or ny_now()
    if now.weekday() >= 5:
        return "closed", "Closed (Weekend)"
    t = now.time()
    if time(9, 30) <= t < time(16, 0):
        return "open", "Market Open"
    if time(4, 0) <= t < time(9, 30):
        return "pre", "Pre-Market"
    if time(16, 0) <= t < time(20, 0):
        return "after", "After-Hours"
    return "closed", "Closed"


def fmt_price(value: Optional[float], decimals: int = 2) -> str:
    if value is None:
        return "—"
    if isinstance(value, float) and math.isnan(value):
        return "—"
    return f"{value:,.{decimals}f}"


def fmt_signed(value: Optional[float], decimals: int = 2) -> str:
    if value is None:
        return "—"
    if isinstance(value, float) and math.isnan(value):
        return "—"
    sign = "+" if value > 0 else ""
    return f"{sign}{value:,.{decimals}f}"


def fmt_pct(value: Optional[float]) -> str:
    if value is None:
        return "—"
    if isinstance(value, float) and math.isnan(value):
        return "—"
    sign = "+" if value > 0 else ""
    return f"{sign}{value:.2f}%"


def decimals_for(symbol: str) -> int:
    return 3 if symbol == "DX-Y.NYB" else 2


def _trend_class(delta: Optional[float]) -> str:
    if delta is None or (isinstance(delta, float) and math.isnan(delta)):
        return "flat"
    if delta > 0:
        return "up"
    if delta < 0:
        return "down"
    return "flat"


def _fi(fi, key):
    """Defensive accessor for yfinance FastInfo (supports dict & attr)."""
    try:
        v = fi[key]
        return v
    except (KeyError, TypeError, AttributeError):
        return getattr(fi, key, None)


# ---------------- data layer ----------------
@st.cache_data(ttl=60, show_spinner=False)
def fetch_history(symbol: str, period: str, interval: str, prepost: bool = False) -> pd.DataFrame:
    df = yf.download(
        tickers=symbol,
        period=period,
        interval=interval,
        prepost=prepost,
        progress=False,
        auto_adjust=False,
        threads=False,
    )
    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df.dropna(how="all")


@st.cache_data(ttl=60, show_spinner=False)
def fetch_quote(symbol: str) -> dict:
    """Latest price, prev close, delta, pct, plus pre/post-market when present."""
    out: dict = {
        "price": None, "prev_close": None, "delta": None, "pct": None,
        "currency": "USD", "market_state": None,
        "pre_price": None, "pre_change": None, "pre_pct": None,
        "post_price": None, "post_change": None, "post_pct": None,
        "error": None,
    }
    try:
        t = yf.Ticker(symbol)
    except Exception as e:
        out["error"] = str(e)
        return out

    # Fast info
    try:
        fi = t.fast_info
        lp = _fi(fi, "last_price")
        pc = _fi(fi, "previous_close")
        cur = _fi(fi, "currency")
        if lp is not None:
            out["price"] = float(lp)
        if pc is not None:
            out["prev_close"] = float(pc)
        if cur:
            out["currency"] = str(cur)
    except Exception:
        pass

    # Fallback via daily history
    if out["price"] is None or out["prev_close"] is None:
        try:
            h = t.history(period="5d", interval="1d", auto_adjust=False)
            if h is not None and len(h) >= 2:
                out["price"] = float(h["Close"].iloc[-1])
                out["prev_close"] = float(h["Close"].iloc[-2])
            elif h is not None and len(h) == 1:
                out["price"] = float(h["Close"].iloc[-1])
        except Exception:
            pass

    # .info — flaky, but exposes pre/post-market
    try:
        info = getattr(t, "info", {}) or {}
        out["market_state"] = info.get("marketState")
        if info.get("preMarketPrice") is not None:
            out["pre_price"] = float(info["preMarketPrice"])
            if info.get("preMarketChange") is not None:
                out["pre_change"] = float(info["preMarketChange"])
            if info.get("preMarketChangePercent") is not None:
                out["pre_pct"] = float(info["preMarketChangePercent"])
        if info.get("postMarketPrice") is not None:
            out["post_price"] = float(info["postMarketPrice"])
            if info.get("postMarketChange") is not None:
                out["post_change"] = float(info["postMarketChange"])
            if info.get("postMarketChangePercent") is not None:
                out["post_pct"] = float(info["postMarketChangePercent"])
    except Exception:
        pass

    # Derive missing values
    if out["price"] is not None and out["prev_close"] not in (None, 0):
        out["delta"] = out["price"] - out["prev_close"]
        out["pct"] = (out["delta"] / out["prev_close"]) * 100.0
    if out["pre_price"] is not None and out["prev_close"] not in (None, 0):
        if out["pre_change"] is None:
            out["pre_change"] = out["pre_price"] - out["prev_close"]
        if out["pre_pct"] is None and out["pre_change"] is not None:
            out["pre_pct"] = (out["pre_change"] / out["prev_close"]) * 100.0
    if out["post_price"] is not None and out["prev_close"] not in (None, 0):
        if out["post_change"] is None:
            out["post_change"] = out["post_price"] - out["prev_close"]
        if out["post_pct"] is None and out["post_change"] is not None:
            out["post_pct"] = (out["post_change"] / out["prev_close"]) * 100.0

    return out


# ---------------- card components ----------------
def _arrow(trend: str) -> str:
    return {"up": "▲", "down": "▼"}.get(trend, "▬")


def render_metric_card(asset: dict, q: dict) -> None:
    dec = decimals_for(asset["symbol"])
    trend = _trend_class(q.get("delta"))
    unit_html = f'<span class="unit">{asset["unit"]}</span>' if asset["unit"] else ""
    st.markdown(
        f"""
        <div class="gd-card {trend}">
          <div class="head">
            <div class="name">{asset.get("icon", "")} {asset["name"]}</div>
            <div class="symbol">{asset["symbol"]}</div>
          </div>
          <div class="price">{fmt_price(q.get("price"), dec)}{unit_html}</div>
          <div class="delta">
            <span>{_arrow(trend)} {fmt_signed(q.get("delta"), dec)}</span>
            <span class="pill">{fmt_pct(q.get("pct"))}</span>
          </div>
          <div class="secondary"><span class="lbl">Prev Close</span> {fmt_price(q.get("prev_close"), dec)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_gdx_card(q: dict) -> None:
    dec = 2
    state, _ = market_status()
    has_pre = q.get("pre_price") is not None and (
        state == "pre" or (q.get("market_state") in ("PRE", "PREPRE"))
    )

    reg_trend = _trend_class(q.get("delta"))
    reg_price = fmt_price(q.get("price"), dec)
    reg_delta = fmt_signed(q.get("delta"), dec)
    reg_pct = fmt_pct(q.get("pct"))

    if has_pre:
        pre_trend = _trend_class(q.get("pre_change"))
        body = f"""
          <div class="gd-pre-banner"><span class="dot"></span> Pre-Market</div>
          <div class="price">${fmt_price(q.get("pre_price"), dec)}</div>
          <div class="delta">
            <span>{_arrow(pre_trend)} {fmt_signed(q.get("pre_change"), dec)}</span>
            <span class="pill">{fmt_pct(q.get("pre_pct"))}</span>
          </div>
          <div class="secondary"><span class="lbl">Prev Close</span> ${fmt_price(q.get("prev_close"), dec)}</div>
          <div class="secondary"><span class="lbl">Last Regular</span> ${reg_price} ({reg_delta} · {reg_pct})</div>
        """
        card_trend = pre_trend
    else:
        post_html = ""
        if q.get("post_price") is not None:
            post_html = (
                f'<div class="secondary"><span class="lbl">After-Hours</span> '
                f'${fmt_price(q.get("post_price"), dec)} '
                f'({fmt_signed(q.get("post_change"), dec)} · {fmt_pct(q.get("post_pct"))})</div>'
            )
        body = f"""
          <div class="price">${reg_price}</div>
          <div class="delta">
            <span>{_arrow(reg_trend)} {reg_delta}</span>
            <span class="pill">{reg_pct}</span>
          </div>
          <div class="secondary"><span class="lbl">Prev Close</span> ${fmt_price(q.get("prev_close"), dec)}</div>
          {post_html}
        """
        card_trend = reg_trend

    st.markdown(
        f"""
        <div class="gd-card gdx {card_trend}">
          <div class="head">
            <div class="name">{GDX["icon"]} {GDX["name"]}</div>
            <div class="symbol">{GDX["symbol"]}</div>
          </div>
          {body}
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------- charts ----------------
def make_chart(df: pd.DataFrame, symbol: str, interval: str) -> go.Figure:
    fig = go.Figure()
    if df is None or df.empty:
        fig.update_layout(
            template="plotly_dark", height=380,
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            annotations=[dict(text="No data available", showarrow=False,
                              font=dict(color="#94a3b8", size=14),
                              xref="paper", yref="paper", x=0.5, y=0.5)],
        )
        return fig

    has_ohlc = all(c in df.columns for c in ("Open", "High", "Low", "Close"))
    use_candles = has_ohlc and symbol != "DX-Y.NYB"

    if use_candles:
        fig.add_trace(go.Candlestick(
            x=df.index,
            open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"],
            name=symbol,
            increasing=dict(line=dict(color="#22c55e"), fillcolor="#22c55e"),
            decreasing=dict(line=dict(color="#ef4444"), fillcolor="#ef4444"),
            showlegend=False,
        ))
        ymin = float(df["Low"].min())
        ymax = float(df["High"].max())
    else:
        y = df["Close"] if "Close" in df.columns else df.iloc[:, 0]
        first = float(y.iloc[0])
        last = float(y.iloc[-1])
        line_color = "#22c55e" if last >= first else "#ef4444"
        fill_color = "rgba(34,197,94,0.10)" if last >= first else "rgba(239,68,68,0.10)"
        fig.add_trace(go.Scatter(
            x=df.index, y=y, mode="lines",
            line=dict(color=line_color, width=2),
            fill="tozeroy", fillcolor=fill_color,
            hovertemplate="%{x|%b %d %H:%M}<br><b>%{y:,.3f}</b><extra></extra>",
            showlegend=False,
        ))
        ymin = float(y.min())
        ymax = float(y.max())

    pad = (ymax - ymin) * 0.08
    if pad <= 0:
        pad = max(abs(ymax) * 0.001, 0.01)

    rangebreaks = []
    if interval == "1d":
        rangebreaks.append(dict(bounds=["sat", "mon"]))
    if symbol == "GDX" and interval in ("1m", "15m", "1h"):
        rangebreaks.append(dict(bounds=[20, 4], pattern="hour"))
        rangebreaks.append(dict(bounds=["sat", "mon"]))

    fig.update_layout(
        template="plotly_dark",
        height=380,
        margin=dict(l=10, r=10, t=10, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        hovermode="x unified",
        font=dict(color="#cbd5e1"),
        xaxis=dict(
            showgrid=False, showline=False, zeroline=False,
            rangeslider=dict(visible=False),
            rangebreaks=rangebreaks,
            tickfont=dict(color="#94a3b8"),
        ),
        yaxis=dict(
            showgrid=True, gridcolor="rgba(148,163,184,0.10)",
            zeroline=False, tickfont=dict(color="#94a3b8"),
            range=[ymin - pad, ymax + pad],
        ),
    )
    return fig


def render_asset_charts(symbol: str) -> None:
    tabs = st.tabs([tf[0] for tf in TIMEFRAMES])
    for tab, (label, period, interval, prepost) in zip(tabs, TIMEFRAMES):
        with tab:
            try:
                df = fetch_history(symbol, period, interval, prepost=prepost)
            except Exception as e:
                st.error(f"Could not load {label} data for {symbol}: {e}")
                continue
            if df.empty:
                st.info(f"No {label.lower()} data returned for {symbol}.")
                continue
            fig = make_chart(df, symbol, interval)
            st.plotly_chart(
                fig,
                use_container_width=True,
                config={"displayModeBar": False},
                key=f"chart_{symbol}_{label}",
            )


# ---------------- layout ----------------
def render_header() -> None:
    now = ny_now()
    state, label = market_status(now)
    clock = now.strftime("%a %b %d · %I:%M:%S %p")
    st.markdown(
        f"""
        <div class="gd-header">
          <div class="gd-title">Metals &amp; Dollar <span class="accent">Dashboard</span></div>
          <div class="gd-header-right">
            <div class="gd-clock"><span class="label">NY</span>{clock}</div>
            <div class="gd-badge {state}"><span class="dot"></span>{label}</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_metric_row() -> None:
    cols = st.columns(len(ASSETS), gap="medium")
    for col, asset in zip(cols, ASSETS):
        with col:
            try:
                q = fetch_quote(asset["symbol"])
            except Exception as e:
                st.error(f"{asset['symbol']}: {e}")
                q = {}
            render_metric_card(asset, q)


def render_gdx_row() -> None:
    try:
        q = fetch_quote(GDX["symbol"])
    except Exception as e:
        st.error(f"{GDX['symbol']}: {e}")
        q = {}
    render_gdx_card(q)


def render_section(symbol: str, name: str) -> None:
    st.markdown(
        f'<div class="gd-section-title">{name} <span class="sym">· {symbol}</span></div>',
        unsafe_allow_html=True,
    )
    render_asset_charts(symbol)


def render_footer() -> None:
    updated = ny_now().strftime("%I:%M:%S %p ET")
    st.markdown(
        f"""
        <div class="gd-foot">
          <span>Data: Yahoo Finance via yfinance · auto-refresh every 60s</span>
          <span>Last updated {updated}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------- main ----------------
render_header()
render_metric_row()
st.markdown("<div style='height:.8rem'></div>", unsafe_allow_html=True)
render_gdx_row()

for asset in ASSETS:
    render_section(asset["symbol"], asset["name"])
render_section(GDX["symbol"], GDX["name"])

render_footer()
