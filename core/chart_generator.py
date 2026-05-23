import io
import logging
import os
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)

try:
    import mplfinance as mpf
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.lines as mlines
    CHART_AVAILABLE = True
except ImportError:
    CHART_AVAILABLE = False
    logger.warning("mplfinance/matplotlib not installed — chart generation disabled")

try:
    import pandas_ta as ta
    TA_AVAILABLE = True
except ImportError:
    TA_AVAILABLE = False


DARK_STYLE = {
    "base_mpl_style": "dark_background",
    "marketcolors": None,
    "facecolor": "#1a1a2e",
    "figcolor": "#1a1a2e",
    "gridcolor": "#2d2d44",
    "gridstyle": "--",
    "gridaxis": "both",
    "edgecolor": "#2d2d44",
    "textcolor": "#e0e0e0",
    "rc": {
        "axes.labelcolor": "#e0e0e0",
        "xtick.color": "#e0e0e0",
        "ytick.color": "#e0e0e0",
    },
}


class ChartGenerator:
    def __init__(self, output_dir: str = "data"):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

    def generate(
        self,
        df: pd.DataFrame,
        symbol: str,
        action: str,
        entry_price: Optional[float] = None,
        sl: Optional[float] = None,
        tp: Optional[float] = None,
        candles: int = 100,
    ) -> Optional[bytes]:
        if not CHART_AVAILABLE:
            return None
        if df.empty:
            return None

        try:
            plot_df = df.tail(candles).copy()

            # compute overlays
            close = plot_df["close"]
            ema20 = close.ewm(span=20, adjust=False).mean()
            ema50 = close.ewm(span=50, adjust=False).mean()

            if TA_AVAILABLE:
                bb = ta.bbands(close, length=20, std=2)
                bb_upper = bb["BBU_20_2.0"] if bb is not None else None
                bb_lower = bb["BBL_20_2.0"] if bb is not None else None
                rsi_series = ta.rsi(close, length=14)
            else:
                bb_upper = close.rolling(20).mean() + 2 * close.rolling(20).std()
                bb_lower = close.rolling(20).mean() - 2 * close.rolling(20).std()
                rsi_series = None

            # build addplots
            ap = [
                mpf.make_addplot(ema20, panel=0, color="#29b6f6", width=1.2, label="EMA20"),
                mpf.make_addplot(ema50, panel=0, color="#ffa726", width=1.2, label="EMA50"),
            ]
            if bb_upper is not None:
                ap.append(mpf.make_addplot(bb_upper, panel=0, color="#7e57c2",
                                           width=0.8, linestyle="--"))
            if bb_lower is not None:
                ap.append(mpf.make_addplot(bb_lower, panel=0, color="#7e57c2",
                                           width=0.8, linestyle="--"))
            if rsi_series is not None:
                rsi_plot = rsi_series.reindex(plot_df.index)
                ap.append(mpf.make_addplot(rsi_plot, panel=2, color="#ef5350",
                                           width=1.0, ylabel="RSI"))

            # entry arrow
            if entry_price is not None and action in ("BUY", "SELL"):
                arrow_series = pd.Series(index=plot_df.index, dtype=float)
                arrow_series.iloc[-1] = entry_price
                color = "#66bb6a" if action == "BUY" else "#ef5350"
                marker = "^" if action == "BUY" else "v"
                ap.append(mpf.make_addplot(arrow_series, panel=0, type="scatter",
                                           markersize=150, marker=marker, color=color))

            title = f"{symbol} M15 — {action}"
            if entry_price:
                title += f" @ {entry_price:,.5f}"

            mc = mpf.make_marketcolors(
                up="#26a69a", down="#ef5350",
                edge="inherit", wick="inherit",
                volume={"up": "#26a69a", "down": "#ef5350"},
            )
            style = mpf.make_mpf_style(
                base_mpf_style="nightclouds",
                marketcolors=mc,
                facecolor="#1a1a2e",
                figcolor="#1a1a2e",
                gridcolor="#2d2d44",
                gridstyle="--",
                rc={"axes.labelcolor": "#e0e0e0",
                    "xtick.color": "#e0e0e0",
                    "ytick.color": "#e0e0e0"},
            )

            panel_ratios = (4, 1, 1) if rsi_series is not None else (4, 1)
            num_panels = 3 if rsi_series is not None else 2

            fig, axes = mpf.plot(
                plot_df,
                type="candle",
                style=style,
                title=f"\n{title}",
                addplot=ap,
                volume=True,
                panel_ratios=panel_ratios,
                figsize=(14, 8),
                returnfig=True,
                warn_too_much_data=200,
            )

            # SL / TP horizontal lines
            ax_main = axes[0]
            if sl:
                ax_main.axhline(sl, color="#ef5350", linestyle=":", linewidth=1.2, label=f"SL {sl:,.5f}")
            if tp:
                ax_main.axhline(tp, color="#66bb6a", linestyle=":", linewidth=1.2, label=f"TP {tp:,.5f}")
            if sl or tp:
                ax_main.legend(loc="upper left", fontsize=8,
                               facecolor="#1a1a2e", labelcolor="#e0e0e0")

            # export to bytes
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=120, bbox_inches="tight",
                        facecolor="#1a1a2e")
            plt.close(fig)
            buf.seek(0)
            return buf.read()

        except Exception as e:
            logger.error("Chart generation error: %s", e)
            return None
