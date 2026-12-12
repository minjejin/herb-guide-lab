"""C 단계 12번: 근거 비중 갱신(결정론, 설계안 5.3).

문헌 규칙표 결과는 바꾸지 않고, 연구실 재현 결과를 별도 층으로 얹은 근거 표 새 버전을 만든다.
- REPRODUCED: 확실성 한 단계 올림(최대 높음), LAB_REPRODUCED 표시
- CONTRADICTED: 한 단계 낮춤, LAB_CONTRADICTED 표시
- UNDETERMINED: 그대로, LAB_UNDETERMINED 표시
연구실 결과는 상대 조성(%) 기준이고, 문헌 묶음은 함량 기준(예: 건물중당)일 수 있다. 같은 성분이면 방향만 비교한다.
"""
from __future__ import annotations

from herb_ai.domain.literature import CERTAINTY_ORDER
from herb_ai.domain.round1 import Round1Report
from herb_ai.knowledge.criteria import EvidenceTable


def apply_lab_layer(table: EvidenceTable, report: Round1Report) -> tuple[EvidenceTable, list[dict]]:
    layer = []
    status: dict[str, tuple[str, str]] = {}     # 묶음 ID → (재현 판정, 효과 ID)
    for res in report.results:
        for e in res.effects:
            for bid in e.literature_bundles:
                status[bid] = (e.reproduction, e.effect_id)
    new_bundles = []
    for b in table.bundles:
        if b.bundle_id not in status:
            new_bundles.append(b)
            continue
        rep, eff = status[b.bundle_id]
        i = CERTAINTY_ORDER.index(b.certainty)
        if rep == "REPRODUCED":
            j, flag = max(0, i - 1), "LAB_REPRODUCED"
        elif rep == "CONTRADICTED":
            j, flag = min(3, i + 1), "LAB_CONTRADICTED"
        else:
            j, flag = i, "LAB_UNDETERMINED"
        nb = b.model_copy(update={
            "certainty": CERTAINTY_ORDER[j], "flags": b.flags + [flag],
            "certainty_trace": b.certainty_trace + [f"연구실 재현 {rep}({eff}) → {CERTAINTY_ORDER[i].value}"
                                                    f"→{CERTAINTY_ORDER[j].value}"]})
        new_bundles.append(nb)
        layer.append({"bundle_id": b.bundle_id, "reproduction": rep, "lab_cell": eff.replace("EFF:", "LAB:"),
                      "certainty_before": CERTAINTY_ORDER[i].value, "certainty_after": CERTAINTY_ORDER[j].value})
    return EvidenceTable(assessments=table.assessments, cells=table.cells, bundles=new_bundles,
                         excluded_experiments=table.excluded_experiments, rule_version=table.rule_version,
                         catalog_version=table.catalog_version), layer
