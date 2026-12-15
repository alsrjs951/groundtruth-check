"""외부 리소스 없이 여는 집계 보고서. 원문과 판정 이력은 입력받지 않는다."""

from html import escape
from importlib import resources

from .summary import LIMIT, METHOD, REASONS, SUCCESS, UNIT, display_name, percentage

SEGMENTS = (
    ("prior", "기존 판정"),
    ("reviewed", "추가 판정"),
    ("skipped", "완료 후 생략"),
    ("unresolved", "미결 후보"),
)


def comparison(group):
    final = group["final"]
    if final is None:
        return """
        <div class="notice">
          <h3>성공률과 절감률을 보류합니다</h3>
          <p>미결 질문이 남았습니다. 같은 입력과 이력으로 검수를 이어가세요.
          미결 후보는 앞으로 확인할 수 있는 최대 건수입니다.</p>
        </div>"""
    n = group["questions"]
    scores = "".join(
        f"<div><dt>{label}</dt><dd><strong>{percentage(final[key + '_success'])}</strong>"
        f"<span>{final[key + '_hits']:,} / {n:,}개 성공</span></dd></div>"
        for label, key in (("기존 검색 A", "a"), ("비교 검색 B", "b"))
    )
    return f"""
    <div class="result">
      <h3>질문별 성공률 <small>Success@{group["k"]}</small></h3>
      <dl class="scores">{scores}</dl>
      <p><span>A만 성공한 질문 <b>{final["a_only_hits"]:,}개</b></span>
         <span>B만 성공한 질문 <b>{final["b_only_hits"]:,}개</b></span></p>
    </div>"""


def workload(group):
    pairs, final = group["pairs"], group["final"]
    if not pairs["joint"]:
        return "<p>두 설정 모두 검색 결과가 없어 검수 대상과 절감률이 없습니다.</p>"
    segments = SEGMENTS if final is None else SEGMENTS[:-1]
    bar = "".join(
        f'<i class="{key}" style="flex:{pairs[key]}"></i>'
        for key, _ in segments
        if pairs[key]
    )
    legend = "".join(
        f'<div><dt><i class="{key}"></i>{label}</dt><dd>{pairs[key]:,}건</dd></div>'
        for key, label in segments
    )
    if final is None:
        detail = (
            f"<p>B에만 있는 후보 {pairs['candidates']:,}건 중 "
            f"{pairs['reviewed']:,}건을 판정했습니다.</p>"
        )
    else:
        detail = f"""
        <table>
          <caption>판정 범위에 따른 검수량 비교</caption>
          <thead><tr><th scope="col">범위</th><th scope="col">합동 검수</th>
            <th scope="col">선택적 검수</th><th scope="col">절감률</th></tr></thead>
          <tbody>
            <tr><th scope="row">추가 판정</th><td>{pairs["candidates"]:,}건</td>
              <td>{pairs["reviewed"]:,}건</td><td>{percentage(final["additional_reduction"])}</td></tr>
            <tr><th scope="row">기존 포함</th><td>{pairs["joint"]:,}건</td>
              <td>{pairs["judged"]:,}건</td><td>{percentage(final["total_reduction"])}</td></tr>
          </tbody>
        </table>
        <p class="method">{METHOD}</p>"""
    return f"""
    <div class="bar" aria-hidden="true">{bar}</div>
    <dl class="key">{legend}</dl>
    {detail}"""


def section(group, index):
    n, pending = group["questions"], group["reasons"]["pending"]
    if pending:
        status = f'<p class="pending">{n - pending:,}개 완료 · {pending:,}개 미결</p>'
    else:
        status = f'<p class="done">질문 {n:,}개 모두 완료</p>'
    reasons = "".join(
        f"<div><dt>{label}</dt><dd>{group['reasons'][key]:,}개</dd></div>"
        for key, label in REASONS.items()
        if key != "pending" or pending
    )
    snapshot = escape(display_name(group["snapshot"]))
    return f"""
    <section aria-labelledby="group-{index}">
      <div class="context">
        <h2 id="group-{index}">상위 {group["k"]}개 <span>판본 <bdi>{snapshot}</bdi></span></h2>
        {status}
      </div>
      {comparison(group)}
      <div class="work">
        <h3>검수량 <small>질문–문장 쌍</small></h3>
        {workload(group)}
      </div>
      <details open>
        <summary>판정 사유별 질문 수</summary>
        <dl>{reasons}</dl>
      </details>
    </section>"""


def render_report(summary):
    css = (
        resources.files("groundtruth")
        .joinpath("report.css")
        .read_text(encoding="utf-8")
    )
    groups = "".join(section(g, i) for i, g in enumerate(summary["groups"]))
    source = "가상 예제" if summary["demo"] else "로컬 검수"
    return f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Content-Security-Policy"
        content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
  <title>검색 성공 비교 | GroundTruth Lab</title>
  <style>{css}</style>
</head>
<body>
  <header>
    <div class="brand">
      <svg aria-hidden="true" width="32" height="30" viewBox="0 0 32 30" fill="none">
        <path d="M2 4H19M2 14H13M2 24H9" stroke="currentColor" stroke-width="4"/>
        <path d="M14 18L20 24L30 10" stroke="var(--teal)" stroke-width="4"/>
      </svg>
      GroundTruth Lab
    </div>
    <span>{source} <bdi>v{escape(summary["tool_version"])}</bdi></span>
  </header>
  <main>
    <h1>검색 성공 비교</h1>
    <p>{SUCCESS}</p>
    {groups}
  </main>
  <footer>
    <h2>결과를 읽을 때</h2>
    <p>{LIMIT}</p>
    <p>{UNIT}</p>
    <p>같은 판본에서 같은 기준으로 판정했다고 가정합니다. 기존 판정에 오류가 있으면 결과도 달라집니다.</p>
  </footer>
</body>
</html>
"""
