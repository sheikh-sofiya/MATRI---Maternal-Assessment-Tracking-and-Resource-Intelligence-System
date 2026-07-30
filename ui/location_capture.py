from __future__ import annotations

from datetime import datetime
from typing import Any

import streamlit as st

try:
    from streamlit_geolocation import streamlit_geolocation
except Exception:  # Optional dependency; manual verified coordinates remain available.
    streamlit_geolocation = None


def _valid_coordinate(value: Any, low: float, high: float) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if low <= number <= high else None


def normalized_location(raw: dict[str, Any] | None, source: str = "Browser GPS") -> dict[str, Any] | None:
    """Return a validated location payload without inventing any coordinate."""
    if not raw:
        return None
    latitude = _valid_coordinate(raw.get("latitude"), -90, 90)
    longitude = _valid_coordinate(raw.get("longitude"), -180, 180)
    if latitude is None or longitude is None:
        return None
    accuracy = raw.get("accuracy")
    try:
        accuracy = float(accuracy) if accuracy not in (None, "") else None
    except (TypeError, ValueError):
        accuracy = None
    return {
        "latitude": latitude,
        "longitude": longitude,
        "accuracy": accuracy,
        "source": source,
        "captured_at": datetime.now().isoformat(timespec="seconds"),
        "confirmed": True,
    }


def capture_browser_location(storage_key: str, lang: str = "en") -> dict[str, Any] | None:
    """Render browser geolocation when available and persist only validated output.

    The optional component asks the browser/user for permission. If unavailable or denied,
    no location is fabricated; the caller can present manual coordinate fields.
    """
    saved = st.session_state.get(storage_key)
    if streamlit_geolocation is None:
        st.info(
            "Browser GPS component is unavailable in this environment. Enter verified coordinates manually or leave them blank for later verification."
            if lang == "en"
            else "इस वातावरण में ब्राउज़र GPS घटक उपलब्ध नहीं है। सत्यापित निर्देशांक स्वयं भरें या बाद में सत्यापन के लिए खाली छोड़ें।"
        )
        return saved

    st.caption(
        "Use the location button below and allow browser permission. MATRI saves coordinates only after you confirm them."
        if lang == "en"
        else "नीचे स्थान बटन का उपयोग करें और ब्राउज़र अनुमति दें। MATRI केवल आपकी पुष्टि के बाद निर्देशांक सहेजता है।"
    )
    try:
        raw = streamlit_geolocation()
    except Exception as exc:
        st.warning(
            ("Browser location could not be read. Manual entry remains available. " if lang == "en" else "ब्राउज़र स्थान नहीं पढ़ा जा सका। मैनुअल प्रविष्टि उपलब्ध है। ")
            + str(exc)
        )
        return saved

    location = normalized_location(raw)
    if location:
        st.session_state[storage_key] = location
        saved = location
    if saved:
        accuracy_text = f" ±{saved['accuracy']:.0f} m" if saved.get("accuracy") is not None else ""
        st.success(
            (f"Location captured: {saved['latitude']:.6f}, {saved['longitude']:.6f}{accuracy_text}" if lang == "en"
             else f"स्थान प्राप्त हुआ: {saved['latitude']:.6f}, {saved['longitude']:.6f}{accuracy_text}")
        )
    return saved


def manual_location(latitude: Any, longitude: Any, confirmed: bool = False) -> dict[str, Any] | None:
    lat = _valid_coordinate(latitude, -90, 90)
    lon = _valid_coordinate(longitude, -180, 180)
    if lat is None or lon is None:
        return None
    return {
        "latitude": lat,
        "longitude": lon,
        "accuracy": None,
        "source": "Beneficiary-confirmed manual coordinates",
        "captured_at": datetime.now().isoformat(timespec="seconds"),
        "confirmed": bool(confirmed),
    }
