Input:
신고자 ID: U109
신고 원문:
운영자님 신고드려요. M-261006-0191 경기에서 LazyTiger 유저가 조준이 비정상적으로 빠르고 대부분 헤드샷이었어요. 피해를 본 사람은 1명입니다.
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
신고 접수 부탁드립니다.
M-261002-0204 경기에서 SilentHornet 유저가 벽 뒤에 있는데도 위치를 다 아는 것처럼 쐈어요. 또 혐오 표현을 계속 채팅에 썼어요.
피해를를 본 사람은 5명입니다.
Facts:
- get_match_record(M-261002-0204): mode=normal, 참가자 10명, 대상 헤드샷률 0.92, AFK 11초, 팀킬 0회, 치트 플래그 1건, 버그 플래그 0건, 대상 욕설·비하 채팅 4줄, 대상 광고 채팅 0줄
- get_user_profile(SilentHornet): user_id=U027, 제재 0건(90일)
- get_report_history(U027, 90일): 확정 0, 기각 1, 대기 2
Output:
{"claim_checks": [{"claim": "핵(비인가 프로그램) 사용", "fact": "get_match_record: 헤드샷률 0.92, 치트 플래그 1건", "verdict": "supported"}, {"claim": "욕설·비하 채팅", "fact": "get_match_record: 대상 욕설·비하 채팅 4줄", "verdict": "supported"}], "evidence_score": 2, "severity_points": 40, "evidence_points": 30, "recidivism_points": 0, "impact_points": 5, "priority_score": 75, "priority": "P1", "rationale": "SilentHornet 유저: 핵(비인가 프로그램) 사용 뒷받침됨; 욕설·비하 채팅 뒷받침됨. 최근 90일 확정 0건, 합계 75점으로 P1.", "recommended_action": "immediate_review", "flags": []}
---
Input:
신고자 ID: U010
신고 원문:
확인 부탁드립니다.
M-261119-9000 경기에서 QuietGolem 유저가 조준이 비정상적으로 빠르고 대부분 헤드샷이었어요.
피해를 본 사람은 4명입니다.
같은 팀 친구도 봤어요.
제가 과민한 게 아니라는 걸 알아주세요.
게임 분위기가 많이 망가졌어요.
Facts:
- get_match_record(M-261119-9000): found=false
- get_user_profile(QuietGolem): user_id=U024, 제재 0건(90일)
- get_report_history(U024, 90일): 확정 0, 기각 1, 대기 0
Output:
{"claim_checks": [{"claim": "핵(비인가 프로그램) 사용", "fact": null, "verdict": "unverifiable"}], "evidence_score": 1, "severity_points": 40, "evidence_points": 15, "recidivism_points": 0, "impact_points": 0, "priority_score": 55, "priority": "P2", "rationale": "QuietGolem 유저: 핵(비인가 프로그램) 사용 확인 불가. 최근 90일 확정 0건, 합계 55점으로 P2.", "recommended_action": "review", "flags": ["match_not_found"]}
