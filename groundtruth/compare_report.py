"""공유해도 되는 집계만 담는 비교 보고서. 외부 리소스를 사용하지 않는다."""

from html import escape
from importlib import resources

from . import __version__
from .compare_text import ORDERS, WINNERS, action, margin, rate, span


def _chart(name, hits, bounds):
    # 수치와 단위는 항상 텍스트로 쓴다. 도형은 이를 반복하는 시각적 단서다.
    low, high = bounds
    return f"""
    <div class="measure">
      <div class="row">
        <h3>{name} <span>성공 {span(hits)}개</span></h3>
        <strong>{rate(bounds)}</strong>
      </div>
      <div class="track" aria-hidden="true">
        <i style="width:{100 * low:.8f}%"></i>
        <i class="possible" style="width:{100 * (high - low):.8f}%"></i>
      </div>
    </div>"""


def _meaning(state):
    if state.winner == "undecided":
        return "남은 구절을 어떻게 판정하는지에 따라 순위가 달라집니다."
    if state.winner == "tie":
        return "남은 구절의 판정과 관계없이 두 검색기의 성공 수가 같습니다."
    low, high = state.delta_hits
    lead = (low, high) if state.winner == "B" else (-high, -low)
    other = "A" if state.winner == "B" else "B"
    return f"{state.winner}가 성공한 질문은 {other}보다 {span(lead)}개 더 많습니다."


def _delta_chart(bounds):
    low, high = bounds
    start = (low + 1) * 50
    width = (high - low) * 50
    return f"""
      <div class="scale" aria-hidden="true" dir="ltr">
        <div class="axis">
          <i style="left:{start:.8f}%;width:{width:.8f}%"></i>
        </div>
        <div class="ends"><span>−100%p</span><span>0</span><span>+100%p</span></div>
      </div>"""


def _next_step(state):
    text = escape(action(state))
    for token in (
        "--goal scores",
        "--format json",
        "next_reviews",
        "--interactive",
        "--answers",
    ):
        text = text.replace(token, f"<code>{token}</code>")
    return text


def render_comparison_report(state, *, demo=False):
    """상태의 집계 수치와 고정 문구만 사용한다. 입력·이력·다음 요청은 직렬화하지 않는다."""
    css = (
        resources.files("groundtruth")
        .joinpath("compare_report.css")
        .read_text(encoding="utf-8")
    )
    verdict = WINNERS[state.winner]
    goal = "순위" if state.goal == "rank" else "점수"
    status = "점수 확정" if state.scores_complete else "점수 미결"
    source = "가상 예제" if demo else "로컬 비교"
    history = (
        ""
        if state.reviewed is None
        else f" 이력으로 추가한 {state.reviewed:,}건이 포함됩니다."
    )
    return f"""<!doctype html>
<html lang="ko" dir="ltr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Content-Security-Policy"
        content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
  <title>검색 비교 · {verdict} | GroundTruth Lab</title>
  <style>{css}</style>
</head>
<body>
  <header class="row">
    <div class="brand" lang="en">
      <svg aria-hidden="true" width="32" height="30" viewBox="0 0 32 30" fill="none">
        <path d="M2 4H19M2 14H13M2 24H9" stroke="currentColor" stroke-width="4"/>
        <path d="M14 18L20 24L30 10" stroke="var(--teal)" stroke-width="4"/>
      </svg>
      GroundTruth Lab
    </div>
    <span>{source} · v{escape(__version__)}</span>
  </header>
  <main>
    <div class="intro">
      <p>Success@{state.k} &nbsp;·&nbsp; 질문 {state.questions:,}개 &nbsp;·&nbsp; 등급 {state.min_rel} 이상 &nbsp;·&nbsp; {ORDERS[state.order]}</p>
      <h1>표본 순위 <strong>{verdict}</strong></h1>
      <p class="lead">{_meaning(state)}</p>
    </div>
    <section class="scores">
      <div class="row">
        <h2>가능한 성공률</h2>
        <p class="status">{status} · 미결 질문 {state.pending_questions:,}개</p>
      </div>
      <p class="definition">상위 {state.k}개 중 기준을 충족하는 구절이 하나라도 있으면 그 질문은 성공입니다.</p>
      {_chart("A", state.a_hits, state.success_range["A"])}
      {_chart("B", state.b_hits, state.success_range["B"])}
      <p class="key"><span><i aria-hidden="true"></i>확정된 성공</span><span><i class="possible" aria-hidden="true"></i>추가로 가능한 성공</span></p>
      <div class="delta">
        <div>
          <h3>성공률 차이 B−A</h3>
          <strong>{rate(state.delta_range, delta=True)}</strong>
          <p>성공 수 차이 {span(state.delta_hits, signed=True)}개</p>
        </div>
        {_delta_chart(state.delta_range)}
      </div>
      <p class="note">같은 질문의 공통 구절은 두 검색기에 같은 판정을 적용합니다.</p>
      <p class="margin">{margin(state)}</p>
    </section>
    <section class="review">
      <h2>다음 검수 <span>목표는 {goal} 확정</span></h2>
      <dl>
        <div><dt>판정 완료</dt><dd>{state.known_pairs:,}건</dd></div>
        <div><dt>미판정</dt><dd>{state.missing_pairs:,}건</dd></div>
        <div><dt>다음 묶음</dt><dd>{len(state.next_reviews):,}건</dd></div>
      </dl>
      <p class="next">{_next_step(state)}</p>
      <p class="note">질문과 구절의 쌍을 한 건으로 셉니다. 공통 구절은 한 번만 셉니다.{history}</p>
    </section>
  </main>
  <footer>
    <p>같은 판본과 판정 기준을 사용한 표본에만 해당합니다. 실제 서비스의 우위나 검수 시간 절감은 확인할 수 없습니다.</p>
  </footer>
</body>
</html>
"""
