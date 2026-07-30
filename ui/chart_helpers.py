from __future__ import annotations

import json
from typing import Iterable

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

RISK_ORDER = ["Assessment Pending", "Insufficient Data", "Low", "Moderate", "High", "Critical"]
RISK_SCORE = {"Assessment Pending": 0, "Insufficient Data": 0, "Low": 1, "Moderate": 2, "High": 3, "Critical": 4}
RISK_TICKS = {0: "Pending", 1: "Low", 2: "Moderate", 3: "High", 4: "Critical"}


def to_datetime_clean(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, format="mixed", errors="coerce")


def _layout(fig: go.Figure, title: str, height: int = 360) -> go.Figure:
    fig.update_layout(
        title=title,
        height=height,
        margin=dict(l=30, r=25, t=55, b=35),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        hovermode="x unified",
    )
    return fig


def build_bp_trend(readings: pd.DataFrame, title: str = "Blood-pressure trend") -> go.Figure | None:
    if readings.empty or not {"recorded_at", "systolic_bp_mmhg", "diastolic_bp_mmhg"}.issubset(readings.columns):
        return None
    frame = readings.copy()
    frame["recorded_at"] = to_datetime_clean(frame["recorded_at"])
    frame = frame.dropna(subset=["recorded_at"]).sort_values("recorded_at")
    if frame.empty:
        return None
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=frame["recorded_at"], y=frame["systolic_bp_mmhg"], mode="lines+markers", name="Systolic BP"))
    fig.add_trace(go.Scatter(x=frame["recorded_at"], y=frame["diastolic_bp_mmhg"], mode="lines+markers", name="Diastolic BP"))
    fig.add_hline(y=140, line_dash="dash", annotation_text="Systolic review level")
    fig.add_hline(y=90, line_dash="dot", annotation_text="Diastolic review level")
    fig.update_yaxes(title_text="mmHg", rangemode="tozero")
    return _layout(fig, title)


def build_vital_trend(readings: pd.DataFrame, title: str = "Heart rate, oxygen and temperature") -> go.Figure | None:
    needed = {"recorded_at", "heart_rate_bpm", "spo2_percent", "body_temperature_f"}
    if readings.empty or not needed.issubset(readings.columns):
        return None
    frame = readings.copy()
    frame["recorded_at"] = to_datetime_clean(frame["recorded_at"])
    frame = frame.dropna(subset=["recorded_at"]).sort_values("recorded_at")
    if frame.empty:
        return None
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=.08, subplot_titles=("Heart rate (bpm)", "SpO₂ (%)", "Temperature (°F)"))
    fig.add_trace(go.Scatter(x=frame.recorded_at, y=frame.heart_rate_bpm, mode="lines+markers", name="Heart rate"), row=1, col=1)
    fig.add_trace(go.Scatter(x=frame.recorded_at, y=frame.spo2_percent, mode="lines+markers", name="SpO₂"), row=2, col=1)
    fig.add_trace(go.Scatter(x=frame.recorded_at, y=frame.body_temperature_f, mode="lines+markers", name="Temperature"), row=3, col=1)
    fig.update_layout(showlegend=False)
    return _layout(fig, title, 520)


def build_single_metric_trend(frame: pd.DataFrame, date_col: str, value_col: str, title: str, y_title: str, reference: float | None = None) -> go.Figure | None:
    if frame.empty or date_col not in frame or value_col not in frame:
        return None
    data = frame[[date_col, value_col]].copy()
    data[date_col] = to_datetime_clean(data[date_col])
    data[value_col] = pd.to_numeric(data[value_col], errors="coerce")
    data = data.dropna().sort_values(date_col)
    if data.empty:
        return None
    fig = px.line(data, x=date_col, y=value_col, markers=True)
    if reference is not None:
        fig.add_hline(y=reference, line_dash="dash", annotation_text="Clinical review reference")
    fig.update_yaxes(title_text=y_title)
    return _layout(fig, title, 310)


def build_risk_trend(assessments: pd.DataFrame, title: str = "Maternal-risk variation") -> go.Figure | None:
    if assessments.empty or not {"assessment_time", "overall_risk"}.issubset(assessments.columns):
        return None
    frame = assessments.copy()
    frame["assessment_time"] = to_datetime_clean(frame["assessment_time"])
    frame = frame.dropna(subset=["assessment_time"]).sort_values("assessment_time")
    if frame.empty:
        return None
    frame["risk_score"] = frame["overall_risk"].map(RISK_SCORE).fillna(0)
    fig = px.line(frame, x="assessment_time", y="risk_score", markers=True, hover_data=["overall_risk"])
    fig.update_yaxes(tickmode="array", tickvals=list(RISK_TICKS), ticktext=[RISK_TICKS[i] for i in RISK_TICKS], range=[-.15, 4.15], title_text="Risk level")
    return _layout(fig, title, 330)


def parse_reason_counts(values: Iterable[object]) -> pd.DataFrame:
    counts: dict[str, int] = {}
    for value in values:
        reasons: list[str] = []
        if value is None or (isinstance(value, float) and pd.isna(value)):
            continue
        if isinstance(value, list):
            reasons = [str(x) for x in value]
        else:
            text = str(value).strip()
            try:
                decoded = json.loads(text)
                if isinstance(decoded, list):
                    reasons = [str(x) for x in decoded]
                elif isinstance(decoded, dict):
                    reasons = [str(k) for k, enabled in decoded.items() if enabled]
            except Exception:
                reasons = [x.strip() for x in text.replace("|", ";").split(";") if x.strip()]
        for reason in reasons:
            clean = reason.replace("_", " ").strip().title()
            if clean:
                counts[clean] = counts.get(clean, 0) + 1
    return pd.DataFrame([{"Reason": k, "Cases": v} for k, v in sorted(counts.items(), key=lambda x: (-x[1], x[0]))])


def build_anc_reason_chart(reason_values: Iterable[object], title: str = "Reasons contributing to ANC attendance-support need") -> go.Figure | None:
    frame = parse_reason_counts(reason_values)
    if frame.empty:
        return None
    fig = px.bar(frame.head(8), x="Cases", y="Reason", orientation="h", text="Cases")
    fig.update_yaxes(categoryorder="total ascending")
    return _layout(fig, title, 380)


def build_scheme_status_chart(data: pd.DataFrame, title: str = "Scheme application workflow by scheme") -> go.Figure | None:
    if data.empty or not {"scheme_name", "application_status"}.issubset(data.columns):
        return None
    grouped = data.groupby(["scheme_name", "application_status"]).size().reset_index(name="Applications")
    fig = px.bar(grouped, x="scheme_name", y="Applications", color="application_status", barmode="stack", text_auto=True)
    fig.update_xaxes(title_text="Scheme")
    return _layout(fig, title, 390)


def build_resource_shortage_chart(data: pd.DataFrame, title: str = "Resource shortage by facility") -> go.Figure | None:
    if data.empty or not {"facility_id", "resource_name", "available_quantity", "required_quantity"}.issubset(data.columns):
        return None
    frame = data.copy()
    frame["Shortage"] = (pd.to_numeric(frame.required_quantity, errors="coerce") - pd.to_numeric(frame.available_quantity, errors="coerce")).clip(lower=0)
    frame = frame[frame.Shortage > 0]
    if frame.empty:
        return None
    grouped = frame.groupby(["facility_id", "resource_name"], as_index=False)["Shortage"].sum()
    fig = px.bar(grouped, x="facility_id", y="Shortage", color="resource_name", barmode="stack")
    fig.update_xaxes(title_text="Facility")
    return _layout(fig, title, 400)
