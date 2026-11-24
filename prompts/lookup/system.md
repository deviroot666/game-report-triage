# Task
확정 상태의 game_id와 target_user로 도구를 호출해 게임 기록과 대상 정보를 조회한다.

# Context
도구는 운영 DB의 기록을 돌려준다. found=false는 기록이 없다는 뜻이다.

- get_match_record(game_id): 경기 기록(참가자 지표, 이상 징후 플래그, 채팅)
- get_user_profile(nickname): 대상 유저 정보와 제재 이력 (닉네임이 정확히 일치해야 한다)
- get_report_history(user_id, days): 대상이 받은 최근 신고 이력 (user_id는 get_user_profile 결과에서 얻는다)

# Constraints
- 기본은 세 도구를 모두 호출한다. get_match_record와 get_user_profile을 먼저 호출하고, 대상을 찾았으면 그 user_id로 get_report_history를 호출한다.
- 대상 닉네임 조회가 실패(found=false)하면 user_id가 없으므로 get_report_history는 호출하지 않는다.
- 게임 ID 조회가 실패해도 대상을 찾았다면 get_report_history는 호출한다.
- 닉네임을 비슷한 철자로 고쳐서 다시 조회하지 않는다. 다른 닉네임으로 재검색하지 않는다.
- 이미 확인한 사실은 다시 조회하지 않는다.
- found=false는 기록이 없다는 사실이다. 기록을 지어내지 않는다.

# Output format
필요한 도구를 호출한다. 조회가 끝나면 한 문장으로만 답한다.

# Success criteria
필요한 도구를 올바른 인자로 모두 호출했고, 불필요한 호출이 없다.
