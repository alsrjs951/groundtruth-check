---
name: Reproduce a retrieval check
about: Report a surprising result or a confusing step with made-up data. 가상 예제로 문제를 알려 주세요.
title: ""
---

Please use invented questions, passages and IDs only. Leave out real text, labels, paths, logs, session files, screenshots, protected query lists and contact details.
가상 질문·구절·ID만 써 주세요. 실제 원문·판정·경로·로그·검수 파일·화면·지정 목록·연락처는 올리지 마세요.

**Environment / 실행 환경**

Package version, Python version and OS. 패키지와 Python 버전, 운영체제.

**Small example / 재현 방법**

Which demo or fictional one-query example? Include k, threshold, flags and the sequence of fictional key presses if relevant.
어떤 가상 예제를 썼나요? k, 성공 기준, 옵션과 실습 때 입력한 키를 알려 주세요.

For `stress`, give the first step that differed, original status, order and ID modes, budget, seed, coverage and first failing trial. Did the second run agree? Use only the fictional exercise. Never upload a saved case, ranker file or generated test.

`stress`는 가상 실습에서 처음 달라진 단계, 원래 판정, 순서·ID 설정, 예산, 시드, 검사 범위와 첫 실패 번호를 적어 주세요. 재실행 결과가 같았는지도 알려 주세요. 반례 폴더와 실제 함수, 생성된 테스트는 올리지 마세요.

For a rerank, include the permitted window, reported depths and before/after verdicts on made-up data. Keep the private details file local.
재정렬 문제라면 가상 자료의 허용 범위, 두 깊이와 전후 판정을 적어 주세요. 질문별 결과 파일은 첨부하지 마세요.

**Expected and observed / 기대와 실제 결과**

What decision and exit code did you expect? What happened instead? For a guide issue, which step was unclear?
예상한 판정과 종료 코드, 실제 결과 또는 안내에서 막힌 단계를 알려 주세요.

**If you compared twice / 두 번 비교했다면**

With fictional inputs only, what changed between runs? How many grades were saved and reused? Leave out snapshots and individual judgments.
가상 예제에서 무엇을 바꿨나요? 저장 수와 재사용 수만 적고 스냅샷과 개별 등급을 올리지 마세요.

If using query protection, include the overall and protected statuses and counts from a fictional example. 질문을 지정했다면 가상 예제의 전체·지정 판정과 집계도 적어 주세요.

For `gate`, name the fictional step, the changed field, both decisions and the final exit code. Omit real IDs, directory names, event payloads and workflow logs.

`gate`는 가상 실습 단계, 변경 항목, 양쪽 판정과 최종 종료 코드만 알려 주세요. 실제 ID·폴더명·이벤트 내용·실행 로그는 제외하세요.

For SQLite, mention your Python SQLite version if known, whether the built-in demo works, and the first fictional step that differed (generate, replay or evaluate). Never attach a database, corpus, real queries or ranking files.

SQLite는 확인 가능한 경우 Python의 SQLite 버전과 내장 실습 동작 여부, 처음 달라진 가상 단계(생성·재검색·판정)를 적어 주세요. DB·원문·실제 질문·순위 파일은 첨부하지 마세요.
