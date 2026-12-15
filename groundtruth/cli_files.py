"""내장 예제와 새 보고서의 공통 파일 처리."""

import os
import unicodedata
from importlib import resources
from pathlib import Path


def example_dir():
    data = resources.files("groundtruth").joinpath("data")
    if data.is_dir():
        return data
    # 설치하지 않고 소스에서 실행할 때도 같은 예제를 읽는다.
    root = Path(__file__).resolve().parents[1]
    if (root / "pyproject.toml").is_file():
        return root / "examples"
    raise ValueError("내장 예제를 찾을 수 없습니다. 패키지를 다시 설치하세요.")


def copy_example(target, *, comparison=False):
    data = example_dir()
    names = ("cases.jsonl", "answers.jsonl", "README.md")
    if comparison:
        data = data.joinpath("compare")
        names = (
            "baseline.txt",
            "candidate.txt",
            "qrels.txt",
            "qrels-start.txt",
            "README.md",
        )
    files = {name: data.joinpath(name).read_bytes() for name in names}
    try:
        target.mkdir()
    except FileExistsError as exc:
        raise ValueError(
            "예제 경로가 이미 있습니다. 새 폴더 이름을 지정하세요."
        ) from exc
    for name, content in files.items():
        with (target / name).open("xb") as out:
            out.write(content)


def check_report(path, answers):
    # 검수에 앞서 충돌을 알리고, 실제 저장 시에도 배타적으로 생성한다.
    if path.suffix.lower() != ".html" or not path.parent.is_dir():
        raise ValueError("기존 폴더에 새 .html 보고서 경로를 지정하세요.")
    if path.is_symlink() or path.exists():
        raise ValueError("보고서 경로가 이미 있습니다. 새 파일 이름을 지정하세요.")

    def canonical(name):
        return unicodedata.normalize("NFC", os.path.realpath(name)).casefold()

    if answers and canonical(path) == canonical(answers):
        raise ValueError("보고서와 판정 이력은 서로 다른 경로를 사용하세요.")
