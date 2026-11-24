"""Streamlit's built-in English chrome shown in Korean.

Streamlit has no language setting, so: CSS swaps the "Running.../Stop" text and hides Deploy, and a
tiny script (in a zero-height component iframe) translates the ⋮ menu items when they open.
"""

import json

import streamlit as st
import streamlit.components.v1 as components

CSS = """<style>
.stAppDeployButton{display:none !important}
[data-testid="stStatusWidget"] label,
[data-testid="stStatusWidget"] button span{font-size:0 !important}
[data-testid="stStatusWidget"] label::after{content:"실행 중…";font-size:14px}
[data-testid="stStatusWidget"] button span::after{content:"중지";font-size:14px}
</style>"""

# exact menu text -> Korean (the ⋮ menu and its popovers)
MENU_KO = {
    "Rerun": "다시 실행",
    "Clear cache": "캐시 지우기",
    "Print": "인쇄",
    "Record screen": "화면 녹화",
    "Record a screencast": "화면 녹화",
    "Settings": "설정",
    "About": "정보",
    "Report a bug": "버그 신고",
    "Get help": "도움말",
    "Developer options": "개발자 옵션",
    "Deploy this app": "앱 배포",
}

SCRIPT = """<script>
const MAP = __MAP__;
const doc = window.parent.document;
function walk(root) {
  const it = doc.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = it.nextNode())) {
    const t = n.nodeValue.trim();
    if (MAP[t]) n.nodeValue = n.nodeValue.replace(t, MAP[t]);
    else if (t.startsWith("Made with Streamlit"))
      n.nodeValue = t.replace("Made with Streamlit", "Streamlit으로 제작") ;
  }
}
function run() {
  doc.querySelectorAll('[data-testid="stMainMenuPopover"], [data-baseweb="popover"]').forEach(walk);
}
if (!window.parent.__koMenu) {
  window.parent.__koMenu = new window.parent.MutationObserver(run);
  window.parent.__koMenu.observe(doc.body, {childList: true, subtree: true});
}
run();
</script>""".replace("__MAP__", json.dumps(MENU_KO, ensure_ascii=False))


def inject_ko_chrome() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    components.html(SCRIPT, height=0)
