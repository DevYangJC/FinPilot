"""图表生成服务 —— 对话中用数据生成图表（base64 PNG）。"""
from __future__ import annotations
import base64, io, logging
from typing import Any

logger = logging.getLogger(__name__)
CHART_TYPES = ("line", "bar", "pie", "scatter", "area")
_PALETTE = ["#3b82f6", "#8b7cf0", "#f04348", "#1db56c", "#e5a332", "#0ea5e9", "#c49b4c", "#f472b6"]


def generate_chart(data: dict, *, chart_type="line", title="", x_label="", y_label="", width=7, height=4) -> dict:
    if chart_type not in CHART_TYPES:
        chart_type = "line"
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(width, height), dpi=110)
        fig.patch.set_facecolor("#0c1120"); ax.set_facecolor("#0c1120")
        for s in ("top", "right"): ax.spines[s].set_visible(False)
        for s in ("left", "bottom"): ax.spines[s].set_color("#2a3350")
        ax.tick_params(colors="#9da4b8", labelsize=9)
        if chart_type == "pie":
            labels = data.get("labels") or data.get("x") or []; values = data.get("values") or data.get("y") or []
            ax.pie(values, labels=labels, colors=_PALETTE[:len(values)], autopct="%1.1f%%", textprops={"color":"#e8e6e0"}, startangle=90, wedgeprops={"linewidth":1,"edgecolor":"#0c1120"})
        elif chart_type == "bar":
            x = [str(v) for v in (data.get("x") or data.get("labels") or [])]; y = data.get("y") or data.get("values") or []
            ax.bar(x, y, color=_PALETTE[0], width=0.6)
            if x_label: ax.set_xlabel(x_label, color="#9da4b8")
            if y_label: ax.set_ylabel(y_label, color="#9da4b8")
        elif chart_type == "scatter":
            ax.scatter(data.get("x") or [], data.get("y") or [], s=40, color=_PALETTE[0], alpha=0.8)
        elif chart_type == "area":
            x = [str(v) for v in (data.get("x") or [])]; y = data.get("y") or []
            ax.fill_between(range(len(x)), y, color=_PALETTE[0], alpha=0.25); ax.plot(range(len(x)), y, color=_PALETTE[0], linewidth=2)
            ax.set_xticks(range(len(x))); ax.set_xticklabels(x, rotation=30, ha="right")
        else:
            series = data.get("series")
            if isinstance(series, list) and series:
                x = [str(v) for v in (data.get("x") or [])]
                for i, s in enumerate(series):
                    ax.plot(x, s.get("values", []), marker="o", label=s.get("name", f"系列{i+1}"), color=_PALETTE[i%len(_PALETTE)], linewidth=2, markersize=4)
                ax.legend(facecolor="#0c1120", edgecolor="#2a3350", labelcolor="#e8e6e0", fontsize=9)
            else:
                x = [str(v) for v in (data.get("x") or [])]; y = data.get("y") or []
                ax.plot(x, y, marker="o", color=_PALETTE[0], linewidth=2, markersize=4)
            if x_label: ax.set_xlabel(x_label, color="#9da4b8")
            if y_label: ax.set_ylabel(y_label, color="#9da4b8")
        if title: ax.set_title(title, color="#e8e6e0", fontsize=12, pad=12)
        fig.tight_layout()
        buf = io.BytesIO(); fig.savefig(buf, format="png", facecolor=fig.get_facecolor()); plt.close(fig)
        return {"image": base64.b64encode(buf.getvalue()).decode(), "chart_type": chart_type, "title": title}
    except Exception as exc:
        logger.warning("chart_failed: %s", exc)
        return {"error": f"图表生成失败：{type(exc).__name__}: {exc}"}
