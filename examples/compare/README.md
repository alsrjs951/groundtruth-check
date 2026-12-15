# 도서관 질문 네 개로 비교하기 · Four fictional library queries

이 폴더에서 실행한다. A와 B의 상위 두 구절을 확인한다. 실제 서비스나 사람의 검수 기록은 들어 있지 않다.

```sh
groundtruth-lab compare --baseline baseline.txt --candidate candidate.txt --qrels qrels-start.txt --k 2 --report start.html
groundtruth-lab compare --baseline baseline.txt --candidate candidate.txt --qrels qrels.txt --k 2 --report result.html
groundtruth-lab compare --baseline baseline.txt --candidate candidate.txt --qrels qrels.txt --k 2 --goal scores --format json
```

- 처음에는 A가 한 질문에 성공하고 B는 1~4개에 성공할 수 있다. 검수 요청은 세 건이다.
- 세 건을 판정한 `qrels.txt`를 쓰면 B는 최소 두 질문에 성공한다. B 우세가 확정되고 순위 검수를 멈춘다. 한 판정이 틀렸을 때도 우세가 유지된다는 보장은 없다.
- 점수를 확정하려면 마지막 명령에서 요청하는 `room`의 `c4`를 판정한다. `qrels.txt`의 복사본에 `room 0 c4 1`을 새 줄로 추가하고 새 파일을 지정하면 A 1/4, B 3/4가 된다. 0으로 넣으면 B 2/4다. HTML 경로는 매번 새 이름을 쓴다.

Run the three commands in this directory. Three extra judgments settle the ranking. B succeeds on two or three of the four queries, compared with one for A. To settle the scores, append `room 0 c4 1` to a copy of `qrels.txt` and run the last command with that copy. B then succeeds on three queries. A label of 0 would give B two successes. Always choose a new output name for HTML.
