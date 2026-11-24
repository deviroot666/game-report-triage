# ruff: noqa: E501  (Korean UI strings)
"""One address for everything:  streamlit run hub.py

Pages: 케이스 검수 / 신고 분석 / 실험 결과. The analysis page needs the backend; it is started
inside this process on a private port (Fake model unless TRIAGE_LLM_BACKEND=claude-cli is set),
so you only ever open this one address.
"""

import os
import socket
import threading
import time
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)  # triage.yaml and state.db are read from the project root

if not os.environ.get("TRIAGE_LLM_BACKEND") and not os.environ.get("ANTHROPIC_API_KEY"):
    os.environ.setdefault("TRIAGE_FAKE_LLM", "1")

import uvicorn  # noqa: E402
from triage_core.api import create_project_app  # noqa: E402
from triage_core.project import load_project  # noqa: E402

import webui  # noqa: E402
from ui_ko import inject_ko_chrome  # noqa: E402

st.set_page_config(page_title="게임 신고 허브", layout="wide")
inject_ko_chrome()


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@st.cache_resource
def start_backend() -> str:
    """Start the FastAPI backend once per Streamlit server; returns its private URL."""
    port = _free_port()
    server = uvicorn.Server(
        uvicorn.Config(
            create_project_app(load_project()), host="127.0.0.1", port=port, log_level="warning"
        )
    )
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.1)
    return f"http://127.0.0.1:{port}"


webui.BACKEND_URL = start_backend()
mode = "Fake(가짜 응답)" if os.environ.get("TRIAGE_FAKE_LLM") == "1" else "실제 모델"
st.sidebar.caption(f"신고 분석 모드: {mode}")

pages = [
    st.Page("review_app.py", title="케이스 검수", icon="📝", default=True),
    st.Page("app.py", title="신고 분석", icon="🔎"),
    st.Page("results_app.py", title="실험 결과", icon="📊"),
]
st.navigation(pages).run()
