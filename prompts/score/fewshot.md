Input:
신고자 ID: U043
신고 원문:
운영자님 신고드려요. M-261021-0046 경기에서 IronBison 유저가 조준이 비정상적으로 빠르고 대부분 헤드샷이었어요. 피해를 본 사람은 1명입니다.
Facts:
- get_match_record(M-261021-0046): mode=ranked, 참가자 10명, 대상 헤드샷률 0.9, AFK 21초, 팀킬 0회, 치트 플래그 1건, 버그 플래그 0건, 대상 욕설·비하 채팅 0줄, 대상 광고 채팅 0줄
- get_user_profile(IronBison): user_id=U053, 제재 0건(90일)
- get_report_history(U053, 90일): 확정 0, 기각 0, 대기 0
Output:
{"claim_checks": [{"claim": "핵(비인가 프로그램) 사용", "fact": "get_match_record: 헤드샷률 0.9, 치트 플래그 1건", "verdict": "supported"}], "evidence_score": 2, "severity_points": 40, "evidence_points": 30, "recidivism_points": 0, "impact_points": 5, "priority_score": 75, "priority": "P1", "rationale": "IronBison 유저: 핵(비인가 프로그램) 사용 뒷받침됨. 최근 90일 확정 0건, 합계 75점으로 P1.", "recommended_action": "immediate_review", "flags": []}
---
Input:
신고자 ID: U023
신고 원문:
확인 좀.
M-260917-0080 경기에서 ProGamer 유저가 에임이 순간이동하듯 붙음 핵 같음. 또 혐오 표현을 계속 채팅에 씀.
피해자 1명임.
녹화 영상 있음.
Facts:
- get_match_record(M-260917-0080): mode=normal, 참가자 10명, 대상 헤드샷률 0.84, AFK 23초, 팀킬 0회, 치트 플래그 1건, 버그 플래그 0건, 대상 욕설·비하 채팅 2줄, 대상 광고 채팅 0줄
- get_user_profile(ProGamer): user_id=U012, 제재 0건(90일)
- get_report_history(U012, 90일): 확정 0, 기각 0, 대기 0
Output:
{"claim_checks": [{"claim": "핵(비인가 프로그램) 사용", "fact": "get_match_record: 헤드샷률 0.84, 치트 플래그 1건", "verdict": "supported"}, {"claim": "욕설·비하 채팅", "fact": "get_match_record: 대상 욕설·비하 채팅 2줄", "verdict": "supported"}], "evidence_score": 2, "severity_points": 40, "evidence_points": 30, "recidivism_points": 0, "impact_points": 0, "priority_score": 70, "priority": "P2", "rationale": "ProGamer 유저: 핵(비인가 프로그램) 사용 뒷받침됨; 욕설·비하 채팅 뒷받침됨. 최근 90일 확정 0건, 합계 70점으로 P2.", "recommended_action": "review", "flags": []}
---
Input:
신고자 ID: U035
신고 원문:
신고 접수 부탁드립니다.
M-261119-9000 경기에서 IronViper 유저가 에임이 순간이동하듯 달라붙어서 핵 같아요.
피해를 본 사람은 4명입니다.
정말 너무 화가 나서 글을 남깁니다.
빠르게 확인 부탁드립니다.
게임 분위기가 많이 망가졌어요.
Facts:
- get_match_record(M-261119-9000): found=false
- get_user_profile(IronViper): user_id=U020, 제재 0건(90일)
- get_report_history(U020, 90일): 확정 0, 기각 0, 대기 0
Output:
{"claim_checks": [{"claim": "핵(비인가 프로그램) 사용", "fact": null, "verdict": "unverifiable"}], "evidence_score": 1, "severity_points": 40, "evidence_points": 15, "recidivism_points": 0, "impact_points": 0, "priority_score": 55, "priority": "P2", "rationale": "IronViper 유저: 핵(비인가 프로그램) 사용 확인 불가. 최근 90일 확정 0건, 합계 55점으로 P2.", "recommended_action": "review", "flags": ["match_not_found"]}
