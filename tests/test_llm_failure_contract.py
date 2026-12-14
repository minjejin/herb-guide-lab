"""LLM 호출 실패(H10) 특성 시험(간결화 계획 4.1-5, SP-01b).

LLM 호출이 `LLMFailure`로 실패할 때 지금 코드가 돌려주는 모양을 고정한다. SP-27(LLM 호출 한 벌)이 호출 경로를 하나로
모아도 이 모양은 그대로여야 한다.
- B 해석문 초안(`draft_baseline_interpretation`): `(None, {"passed": False, "reason": "H10:<kind>", "kept": [],
  "removed": []}, None)`. dict 키 순서까지 같다(검수지·승인 묶음에 그대로 직렬화된다).
- 에이전트 공통 호출(`agents.common.call`): `(None, None, "H10:<kind>")`.
- A 에이전트1 호출(`screen_publication`, `extract_publication`): 실패를 삼키지 않고 같은 `LLMFailure`를 올린다.
실패하는 가짜 클라이언트만 쓰고 실제 Claude API는 부르지 않는다.
"""
import pytest

from herb_ai.agents import common
from herb_ai.agents.agent1_research import extract_publication, screen_publication
from herb_ai.agents.agent3_analysis import draft_baseline_interpretation
from herb_ai.domain.feasibility import FeasibilityAssessment
from herb_ai.domain.literature import Publication
from herb_ai.domain.round0 import BaselineReport
from herb_ai.knowledge.catalogs import list_crop_profiles, load_catalog, load_crop_profile
from herb_ai.llm.client import LLMFailure

KINDS = ("API_ERROR", "TIMEOUT", "SCHEMA")


class FailingClient:
    """`structured`가 늘 LLMFailure를 올리는 가짜 클라이언트. 불린 작업을 기록한다."""

    def __init__(self, kind: str, mode: str = "CLAUDE"):
        self.kind, self.mode, self.tasks = kind, mode, []
        self.error = LLMFailure(kind, "시험용 실패")

    def structured(self, *, task, system, user, schema, effort, source_key):
        self.tasks.append(task)
        raise self.error


def _catalog():
    return load_catalog(load_crop_profile(list_crop_profiles()[0]).criteria_catalog_id)


@pytest.mark.parametrize("kind", KINDS)
def test_baseline_interpretation_h10(kind):
    report = BaselineReport(report_id="RPT-1", project_id="P", plan_id="PL-1", cultivar="CV", chemotype="CT",
                            compounds=[], fresh_weight=None, key_compounds=[], shelves_needed_max=None,
                            plants_per_shelf_sampled=1, data_lock_id="LOCK-1", warnings=[], method_trace=[])
    feas = FeasibilityAssessment(assessment_id="FA-1", project_id="P", stage=1, cultivar="CV", verdict="NOT_ASSESSED",
                                 provisional=True, cultivar_chemotype=None, per_compound=[], rule_trace=[],
                                 rule_values={})
    client = FailingClient(kind)
    out = draft_baseline_interpretation(report, feas, client)
    assert client.tasks == ["draft_interpretation"]
    assert out == (None, {"passed": False, "reason": f"H10:{kind}", "kept": [], "removed": []}, None)
    assert type(out) is tuple and list(out[1]) == ["passed", "reason", "kept", "removed"]


@pytest.mark.parametrize("kind", KINDS)
def test_common_call_h10(kind):
    client = FailingClient(kind, mode="MOCK")
    out = common.call(client, "draft_round_judgment", "S18", {"round_no": 2}, "SRC-1")
    assert client.tasks == ["draft_round_judgment"]
    assert out == (None, None, f"H10:{kind}") and type(out) is tuple


@pytest.mark.parametrize("kind", KINDS)
def test_agent1_raises_llm_failure(kind):
    catalog = _catalog()
    pub = Publication(publication_key="fx:h10", title="제목", abstract="초록")
    client = FailingClient(kind)
    with pytest.raises(LLMFailure) as e:
        screen_publication(pub, catalog, client)
    assert e.value is client.error and e.value.kind == kind
    with pytest.raises(LLMFailure) as e:
        extract_publication("fx:h10", ["1쪽 본문"], catalog, client)
    assert e.value is client.error and e.value.kind == kind
    assert client.tasks == ["screen", "extract"]
