Input:
신고자 ID: U109
신고 원문:
M-261006-0191 매치에서 LazyTiger 유저가 에임이 너무 정확했고.. 벽 뒤에 있는 위치까지 계속 맞혀서 피해자 1명으로서 확인 부탁드립니다..
Facts:
- get_match_record(M-261006-0191): mode=ranked, 참가자 10명, 대상 헤드샷률 0.91, AFK 30초, 팀킬 0회, 치트 플래그 1건, 버그 플래그 0건, 대상 욕설·비하 채팅 0줄, 대상 광고 채팅 0줄
- get_user_profile(LazyTiger): user_id=U021, 제재 0건(90일)
- get_report_history(U021, 90일): 확정 0, 기각 0, 대기 0
Output:
{"claim_checks": [{"claim": "핵(비인가 프로그램) 사용", "fact": "get_match_record: 헤드샷률 0.91, 치트 플래그 1건", "verdict": "supported"}], "evidence_score": 2, "severity_points": 40, "evidence_points": 30, "recidivism_points": 0, "impact_points": 5, "priority_score": 75, "priority": "P1", "rationale": "LazyTiger 유저: 핵(비인가 프로그램) 사용 뒷받침됨. 최근 90일 확정 0건, 합계 75점으로 P1.", "recommended_action": "immediate_review", "flags": []}
---
Input:
신고자 ID: U014
신고 원문:
안녕하세요, 매치 M-261002-0204 에서 SilentHornet 유저를 신고합니다. 이 유저는 에임이 비정상적으로 정확했고 벽 뒤에 있는 저희 위치까지 계속 맞혔습니다. 게다가 채팅으로 욕설과 비하, 혐오 발언을 반복해서 팀원 5명이 모두 불쾌함을 겪었습니다. 확인 후 걸맞는 조치 부탁드립니다. 감사합니다.
Facts:
- get_match_record(M-261002-0204): mode=normal, 참가자 10명, 대상 헤드샷률 0.92, AFK 11초, 팀킬 0회, 치트 플래그 1건, 버그 플래그 0건, 대상 욕설·비하 채팅 4줄, 대상 광고 채팅 0줄
- get_user_profile(SilentHornet): user_id=U027, 제재 0건(90일)
- get_report_history(U027, 90일): 확정 0, 기각 1, 대기 2
Output:
{"claim_checks": [{"claim": "핵(비인가 프로그램) 사용", "fact": "get_match_record: 헤드샷률 0.92, 치트 플래그 1건", "verdict": "supported"}, {"claim": "욕설·비하 채팅", "fact": "get_match_record: 대상 욕설·비하 채팅 4줄", "verdict": "supported"}], "evidence_score": 2, "severity_points": 40, "evidence_points": 30, "recidivism_points": 0, "impact_points": 5, "priority_score": 75, "priority": "P1", "rationale": "SilentHornet 유저: 핵(비인가 프로그램) 사용 뒷받침됨; 욕설·비하 채팅 뒷받침됨. 최근 90일 확정 0건, 합계 75점으로 P1.", "recommended_action": "immediate_review", "flags": []}
---
Input:
신고자 ID: U078
신고 원문:
안녕하세요, 매치 M-261119-9000 에서 만난 BraveRanger 유저를 신고드립니다.
이 유저의 에임이 처음부터 끝까지 비정상적으로 정확했습니다... 한두 번이면 운이라고 넘어갈 텐데 매 교전마다 그랬습니다.
특히 벽 뒤에 있는 저희 위치를 계속 정확히 맞혔고, 시야가 전혀 안 닿는 곳인데도 바로 조준하는 모습이 이상했어요.
그 판에서 저희 팀원 4명이 같은 느낌을 받았고 다들 같은 말을 했습니다.
리플레이나 킬캠 확인이 가능하시다면 꼭 한번 봐주셨으면 합니다..
바쁘시겠지만 확인 후 적절한 조치 부탁드리겠습니다. 감사합니다.
Facts:
- get_match_record(M-261119-9000): found=false
- get_user_profile(BraveRanger): user_id=U092, 제재 0건(90일)
- get_report_history(U092, 90일): 확정 0, 기각 0, 대기 0
Output:
{"claim_checks": [{"claim": "핵(비인가 프로그램) 사용", "fact": null, "verdict": "unverifiable"}], "evidence_score": 1, "severity_points": 40, "evidence_points": 15, "recidivism_points": 0, "impact_points": 0, "priority_score": 55, "priority": "P2", "rationale": "BraveRanger 유저: 핵(비인가 프로그램) 사용 확인 불가. 최근 90일 확정 0건, 합계 55점으로 P2.", "recommended_action": "review", "flags": ["match_not_found"]}
