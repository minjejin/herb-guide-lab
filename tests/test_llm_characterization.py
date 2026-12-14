"""LLM 검증기·입력 렌더링 특성 시험(간결화 계획 4.1-4, SP-01b).

기준 제품 코드(58d9997)에서 전체 시험을 한 번 돌리며 모은 사례(`tests/golden/llm_cases.json`,
`python -m pytest -q -p tests.golden.harvest_llm`)를 시험을 다시 돌리지 않고 재생해 출력이 같은지 본다.
대상은 `herb_ai.llm.grounding`의 공개 검증 함수(`check_`로 시작하는 함수 전부), `register_round_expectations`,
`herb_ai.llm.prompts.render_input`이다.

**호출 대상 표**(`TARGETS`): 논리 이름 → ("모듈:함수", {인자 이름: "모듈:pydantic 모델"}). 함수나 모델을 옮기는 조각은
이 표의 경로 문자열만 고치고 기대값(`llm_cases.json`)은 그대로 둔다(새 모듈이 `herb_ai.stage_d.pipeline`을 불러올 때
함께 불리지 않으면 이 시험 머리에 import를 더한다). 인자 안의 모델은 그 모델과 필드 주석에서 닿는
모델·Enum으로 되살린다(`model_construct`). 호출 객체 인자(`point_check`)는 수집 때 기록한 (인자 → 결과) 표로 되살리고,
기록에 없는 인자로 불리면 실패한다(검증 함수가 다른 점을 검사하게 바뀌었다). 실제 Claude API는 부르지 않는다.
"""
import json
import sys

import pytest

import herb_ai.stage_d.pipeline  # noqa: F401 - 호출 대상 표의 모듈(llm, domain, stage_d)을 모두 불러 둔다
from tests.golden.harvest_llm import CASES_PATH, canon, expand, load_cases, model_closure, replay, sha, targets

TARGETS = {
    "check_agent2": ("herb_ai.llm.grounding:check_agent2", {"draft": "herb_ai.llm.schemas:Agent2Draft"}),
    "check_answer": ("herb_ai.llm.grounding:check_answer", {"out": "herb_ai.llm.schemas:AnswerOut",
                                                            "catalog": "herb_ai.domain.catalog:CriteriaCatalog"}),
    "check_factor_proposals": ("herb_ai.llm.grounding:check_factor_proposals",
                               {"draft": "herb_ai.llm.schemas:FactorProposalDraft"}),
    "check_interpretation": ("herb_ai.llm.grounding:check_interpretation",
                             {"draft": "herb_ai.llm.schemas:InterpretationDraft"}),
    "check_judgments": ("herb_ai.llm.grounding:check_judgments", {"draft": "herb_ai.llm.schemas:JudgmentDraft"}),
    "check_round_agent2": ("herb_ai.llm.grounding:check_round_agent2",
                           {"draft": "herb_ai.llm.schemas:RoundAgent2Draft"}),
    "check_round_judgments": ("herb_ai.llm.grounding:check_round_judgments",
                              {"draft": "herb_ai.llm.schemas:RoundJudgmentDraft"}),
    "register_round_expectations": ("herb_ai.llm.grounding:register_round_expectations",
                                    {"expectations": "herb_ai.domain.round_d:RoundExpectation"}),
    "render_input": ("herb_ai.llm.prompts:render_input", {}),
}
SHOWN = 5
HARVEST_SKIP = True     # 사례를 모으는 실행(-p tests.golden.harvest_llm)에서는 이 시험을 뺀다(사례 파일을 읽으므로)


def _load(path: str):
    """`모듈:이름`을 찾는다. 모듈은 이미 불러 둔 것만 쓴다(importlib는 inspect_code가 위험 호출로 본다). 표의 모듈이
    없으면 이 시험 머리에서 그 모듈을 import한다."""
    module, _, attr = path.partition(":")
    assert module in sys.modules, f"{module}: 불러 두지 않은 모듈이다(이 시험 머리에서 import한다)"
    return getattr(sys.modules[module], attr)


@pytest.fixture(scope="module")
def cases():
    return load_cases()


def test_llm_cases_cover_targets(cases):
    """사례 파일이 호출 대상 표의 함수를 모두 담고, 기준 제품 코드로 모은 것이며, 크기가 작다."""
    assert set(cases["functions"]) == set(TARGETS)
    assert cases["product_code"]["matches_baseline"] is True, cases["product_code"]
    assert all(entry["cases"] for entry in cases["functions"].values())
    assert CASES_PATH.stat().st_size < 400_000
    # 사례의 입력 해시가 (blob을 펼친) 인자와 맞고 겹치지 않는다(손으로 고친 사례가 없다)
    for name, entry in cases["functions"].items():
        hashes = [sha(canon(expand(c["args"], cases["blobs"]))) for c in entry["cases"]]
        assert hashes == [c["input_hash"] for c in entry["cases"]], name
        assert len(hashes) == len(set(hashes)) and len(hashes) <= cases["max_cases"], name


def test_harvest_targets_match_grounding():
    """지금 grounding의 공개 검증 함수(`check_*`)가 모두 호출 대상 표에 있다(새 검증 함수는 사례를 더 모아야 한다).
    함수를 다른 모듈로 옮긴 뒤에는 그 이름이 grounding에 없어도 된다(표의 경로로 찾는다)."""
    assert set(targets()) <= set(TARGETS)


@pytest.mark.parametrize("name", sorted(TARGETS))
def test_llm_characterization(name, cases):
    path, arg_models = TARGETS[name]
    fn = _load(path)
    models = {arg: model_closure(_load(model)) for arg, model in arg_models.items()}
    entry = cases["functions"][name]
    diffs = []
    for case in entry["cases"]:
        got = replay(fn, case, models, cases["blobs"])
        if canon(got) != canon(case["output"]):
            diffs.append(f"{case['input_hash']} ({case['shape']})"
                         f"\n  기대 {json.dumps(case['output'], ensure_ascii=False)[:400]}"
                         f"\n  실제 {json.dumps(got, ensure_ascii=False)[:400]}")
    assert not diffs, (f"{name}: 사례 {len(entry['cases'])}건 가운데 {len(diffs)}건이 다르다\n"
                       + "\n".join(diffs[:SHOWN]))
