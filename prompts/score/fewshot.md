Input:
신고자 ID: U094
신고 원문:
제목: 상대 유저 에임핵 의심 신고합니다

M-261006-0191 매치에서 IronRaven 유저가 에임이 너무 정확하고... 벽 뒤에 있는 위치까지 계속 맞혀서 팀원 1명이 계속 당했습니다.. 확인 부탁드립니다.
Facts:
- get_match_record(M-261006-0191): mode=ranked, 참가자 10명, 대상 헤드샷률 0.92, AFK 26초, 팀킬 0회, 치트 플래그 1건, 버그 플래그 0건, 대상 욕설·비하 채팅 0줄, 대상 광고 채팅 0줄
- get_user_profile(IronRaven): user_id=U040, 제재 0건(90일)
- get_report_history(U040, 90일): 확정 0, 기각 0, 대기 0
Output:
{"claim_checks": [{"claim": "핵(비인가 프로그램) 사용", "fact": "get_match_record: 헤드샷률 0.92, 치트 플래그 1건", "verdict": "supported"}], "evidence_score": 2, "severity_points": 40, "evidence_points": 30, "recidivism_points": 0, "impact_points": 5, "priority_score": 75, "priority": "P1", "rationale": "IronRaven 유저: 핵(비인가 프로그램) 사용 뒷받침됨. 최근 90일 확정 0건, 합계 75점으로 P1.", "recommended_action": "immediate_review", "flags": []}
---
Input:
신고자 ID: U082
신고 원문:
제목: 에임 핵 의심 및 채팅 욕설 신고

안녕하세요, 운영팀 담당자님께. 매치 M-260917-0265 에서 있었던 일로 신고드립니다.
상대팀 유저 LazyRanger 님이 처음부터 에임이 비정상적으로 정확했습니다.
특히 벽 뒤에 있는 저희 위치까지 계속 정확히 맞혀서, 단순한 실력이라고 보기 어려웠습니다.
저희가 위치를 바꿔도 마치 보이는 것처럼 바로 조준하는 모습이 여러 번 반복되었습니다.
또 해당 유저는 경기 내내 채팅으로 욕설과 비하 발언, 혐오 발언을 계속 했습니다.
이 일로 불쾌함을 느낀 팀원 5명이 모두 같은 내용을 확인했고, 채팅 기록에도 남아 있을 것입니다.
경기 후에도 심한 말이 이어져서 게임을 계속하기가 힘들었습니다.
리플레이와 채팅 로그를 확인해 주시면 감사하겠습니다.
확인 후에 적절한 조치를 해주시기를 정중히 부탁드립니다.
바쁘신데 검토해 주셔서 감사합니다.
Facts:
- get_match_record(M-260917-0265): mode=normal, 참가자 10명, 대상 헤드샷률 0.95, AFK 16초, 팀킬 0회, 치트 플래그 1건, 버그 플래그 0건, 대상 욕설·비하 채팅 4줄, 대상 광고 채팅 0줄
- get_user_profile(LazyRanger): user_id=U026, 제재 0건(90일)
- get_report_history(U026, 90일): 확정 0, 기각 0, 대기 0
Output:
{"claim_checks": [{"claim": "핵(비인가 프로그램) 사용", "fact": "get_match_record: 헤드샷률 0.95, 치트 플래그 1건", "verdict": "supported"}, {"claim": "욕설·비하 채팅", "fact": "get_match_record: 대상 욕설·비하 채팅 4줄", "verdict": "supported"}], "evidence_score": 2, "severity_points": 40, "evidence_points": 30, "recidivism_points": 0, "impact_points": 5, "priority_score": 75, "priority": "P1", "rationale": "LazyRanger 유저: 핵(비인가 프로그램) 사용 뒷받침됨; 욕설·비하 채팅 뒷받침됨. 최근 90일 확정 0건, 합계 75점으로 P1.", "recommended_action": "immediate_review", "flags": []}
---
Input:
신고자 ID: U105
신고 원문:
제목: 상대 유저 에임핵·벽 투시 의심 신고

M-261119-9000 매치에서 QuietPanda 에임 비정상임 ㅡㅡ 벽 뒤에 있는 위치까지 계속 맞힘;;
이 유저 때문에 팀원 5명이 다 같이 당함 ㅠㅠ 한두번이 아니고 라운드 내내 그랫음
확인 좀 부탁해요 제재 꼭 해주세요 😭
Facts:
- get_match_record(M-261119-9000): found=false
- get_user_profile(QuietPanda): user_id=U075, 제재 0건(90일)
- get_report_history(U075, 90일): 확정 0, 기각 0, 대기 2
Output:
{"claim_checks": [{"claim": "핵(비인가 프로그램) 사용", "fact": null, "verdict": "unverifiable"}], "evidence_score": 1, "severity_points": 40, "evidence_points": 15, "recidivism_points": 0, "impact_points": 0, "priority_score": 55, "priority": "P2", "rationale": "QuietPanda 유저: 핵(비인가 프로그램) 사용 확인 불가. 최근 90일 확정 0건, 합계 55점으로 P2.", "recommended_action": "review", "flags": ["match_not_found"]}
