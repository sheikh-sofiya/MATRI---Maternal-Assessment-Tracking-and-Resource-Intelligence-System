"""Import all Streamlit UI modules with lightweight stubs.

This catches missing internal imports without requiring Streamlit/PyDeck in the
artifact-build environment. It is not a replacement for a real browser test.
"""
from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class Session(dict):
    def __getattr__(self, key):
        return self.get(key)

    def __setattr__(self, key, value):
        self[key] = value


class Stub(types.ModuleType):
    def __getattr__(self, name):
        if name in {"dialog", "cache_data", "cache_resource"}:
            return lambda *args, **kwargs: (lambda fn: fn)

        def function(*args, **kwargs):
            return None

        return function


def main() -> None:
    streamlit = Stub("streamlit")
    streamlit.__path__ = []
    streamlit.session_state = Session()
    streamlit.set_page_config = lambda *args, **kwargs: None

    components = Stub("streamlit.components")
    components.__path__ = []
    components_v1 = Stub("streamlit.components.v1")
    components.v1 = components_v1
    streamlit.components = components

    sys.modules["streamlit"] = streamlit
    sys.modules["streamlit.components"] = components
    sys.modules["streamlit.components.v1"] = components_v1

    pydeck = Stub("pydeck")

    class Dummy:
        def __init__(self, *args, **kwargs):
            pass

    pydeck.Deck = pydeck.Layer = pydeck.ViewState = pydeck.Tooltip = Dummy
    sys.modules["pydeck"] = pydeck

    modules = [
        "ui.styles",
        "ui.components",
        "ui.location_capture",
        "ui.auth_ui",
        "ui.beneficiary_ui",
        "ui.field_worker_ui",
        "ui.health_official_ui",
        "app",
    ]
    for module in modules:
        importlib.import_module(module)
        print(f"imported {module}")
    print("UI_IMPORT_SMOKE_OK")


if __name__ == "__main__":
    main()
