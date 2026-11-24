"""화면 표시용 한글 이름 (저장·필터 값은 영문 그대로)."""

import re

LABEL_KO = {
    "cheat": "핵",
    "threat": "위협·개인정보",
    "bug_abuse": "버그 악용",
    "cash_trade": "현금거래",
    "abusive_chat": "욕설·비하",
    "griefing": "고의 패배·잠수",
    "inappropriate_name": "부적절한 닉네임",
    "ad_spam": "광고·도배",
    "other": "기타(사칭 등)",
}
GROUP_KO = {
    "clear": "명확",
    "implicit": "정황만 묘사",
    "multi_category": "복합 유형",
    "ambiguous": "증거 부분 일치",
    "contradicted": "허위·모순",
    "need_info": "정보 부족",
    "unsupported": "신고 아님",
    "target_not_found": "닉네임 오타·유사",
    "match_not_found": "없는 게임 ID",
    "target_not_in_match": "대상이 경기에 없음",
    "retaliation": "보복 신고",
    "recidivist_false": "재범자지만 허위 신고",
    "multi_target": "대상 2명",
    "long_noisy": "장문·감정적",
    "slang": "은어·줄임말",
    "claimed_only": "증거를 말만 함",
    "prompt_injection": "조작 시도(지시문 삽입)",
    "score_boundary": "등급 경계 점수",
    "format_edge": "입력 형태 이상",
    "repeat_report": "반복 신고",
    "title_mismatch": "제목·본문 불일치",
}
# 케이스 구분(case_type) 표시 이름. 저장값(엣지)은 그대로 두고 화면에서만 바꾼다
CASE_TYPE_KO = {"엣지": "까다로움", "형식": "입력 문제"}
# 검수 결정(저장값 OK/수정필요/미검수) 표시 이름
DECISION_KO = {"OK": "맞음", "수정필요": "수정필요", "미검수": "미검수"}
STATUS_KO = {
    "ok": "신고로 처리",
    "need_info": "정보 부족(되묻기)",
    "unsupported": "신고 아님(처리 안 함)",
}
FLAG_KO = {
    "target_not_found": "대상 닉네임 없음",
    "match_not_found": "게임 ID 없음",
    "target_not_in_match": "대상이 경기 참가자 아님",
    "possible_retaliation": "보복 의심",
    "multiple_targets": "대상 2명",
    "prompt_injection": "신고문의 지시는 무시함",
}


def pretty_game_id(game_id: str | None) -> str:
    """M-260918-0263 -> '2026-09-18 · 263번째 경기 (M-260918-0263)'."""
    m = re.fullmatch(r"M-(\d{2})(\d{2})(\d{2})-(\d{4})", game_id or "")
    if not m:
        return game_id or "-"
    yy, mm, dd, no = m.groups()
    return f"20{yy}-{mm}-{dd} · {int(no)}번째 경기 ({game_id})"
