"""A 단계 종단 시험용 가짜 논문 5편과 에이전트1 정답 답(모의 클라이언트 등록용).

모두 테스트 픽스처다(실제 논문이 아니다). 저자·기관·수치는 지어낸 것이다.
- FX-CHEM: 품종 화학형 문헌(Genovese 조성, estragole 미검출)
- FX-P1: 원적색광 → 리날룰·생체중 (그룹 A: 마지막 저자 Park)
- FX-P2: 원적색광 → 리날룰·생체중 (그룹 B)
- FX-P3: UV-B → 유제놀↑·생체중↓ (그룹 A, 향-생육 상충)
- FX-P4: 수확 후 건조만 조작 → 선별에서 제외
"""
from __future__ import annotations


def pub(key, title, abstract, authors, affs, year=2024):
    return {"publication_key": key, "title": title, "abstract": abstract, "doi": None, "year": year,
            "venue": "Fixture Journal", "authors": authors, "affiliations": affs,
            "url": f"https://example.org/{key}", "source_db": ["MANUAL"], "fixture": True}


def A(q, answer=None, quote=None, page=None, value=None, unit=None, item=None, unclear_kind=None):
    d = {"question_id": q, "answer": answer, "quote": quote, "location": f"p.{page}" if page else None}
    if value is not None:
        d["value"] = value
    if unit is not None:
        d["unit"] = unit
    if item is not None:
        d["item"] = item
    if unclear_kind is not None:
        d["unclear_kind"] = unclear_kind
    return d


PUBLICATIONS = {
    "fx:chem": pub("fx:chem", "Essential oil composition of sweet basil cultivars grown under standard conditions",
                   "Leaves of Ocimum basilicum cv. Genovese were hydrodistilled and analysed by GC-MS.",
                   ["Lena Ortiz", "Hana Seo"], ["Fixture University of Agriculture"]),
    "fx:p1": pub("fx:p1", "Far-red light increases linalool in hydroponic basil",
                 "Ocimum basilicum cv. Genovese plants were grown under LED with or without far-red light in a plant factory. "
                 "Linalool content and fresh weight were measured.",
                 ["Ji-woo Lee", "Min Kim", "Soo-jin Park"], ["Fixture National University"]),
    "fx:p2": pub("fx:p2", "Supplemental far-red lighting and volatile terpenes of sweet basil",
                 "We tested the effect of supplemental far-red light on Ocimum basilicum 'Genovese' in growth chambers. "
                 "Essential oil compounds and biomass were measured.",
                 ["Ana Silva", "Rui Costa"], ["Instituto Ficticio de Horticultura"]),
    "fx:p3": pub("fx:p3", "UV-B pre-harvest treatment raises eugenol but reduces growth of basil",
                 "Ocimum basilicum cv. Genovese was exposed to UV-B before harvest in a plant factory. "
                 "Eugenol increased while fresh weight decreased.",
                 ["Dae-ho Choi", "Min Kim", "Soo-jin Park"], ["Fixture National University"]),
    "fx:p4": pub("fx:p4", "Drying temperature changes aroma retention of basil leaves",
                 "Harvested Ocimum basilicum leaves were dried at 40 or 60 °C. "
                 "Only post-harvest drying was manipulated and volatile retention was measured.",
                 ["Tom Grey"], ["Fixture Food Institute"]),
}

ROLES = {"fx:chem": "CHEMOTYPE", "fx:p1": "CANDIDATE", "fx:p2": "CANDIDATE", "fx:p3": "CANDIDATE",
         "fx:p4": "CANDIDATE"}

SOURCES = {
    "fx:chem": [
        "Essential oil composition of sweet basil cultivars. Plants of Ocimum basilicum cv. Genovese were grown "
        "in a greenhouse under standard practice.",
        "Table 1. Relative composition (% of total peak area) of the essential oil. Linalool 52.3 Eugenol 12.1 "
        "1,8-Cineole 7.4 Estragole nd. The oil was obtained by hydrodistillation and quantified as relative peak area."
        " nd: not detected.",
    ],
    "fx:p1": [
        "Far-red light increases linalool in hydroponic basil. Ocimum basilicum cv. Genovese was grown in a "
        "plant factory using deep flow technique hydroponics. Two light treatments were compared: white LED (FR0) "
        "and white LED plus far-red at 30 umol m-2 s-1 (FR30). PPFD was 200 umol m-2 s-1 with a 16 h photoperiod.",
        "Each treatment occupied one chamber and plants were the statistical replicates (n = 4 plants). "
        "The experiment was repeated twice with treatments swapped between chambers. All plants grown were analysed. "
        "Compounds were identified with authentic standards and quantified with an internal standard. "
        "All detected compounds are reported. Air temperature and leaf temperature were measured and did not differ "
        "between treatments. Plants were harvested at the vegetative stage 35 days after transplanting. "
        "Essential oil was obtained by steam distillation and expressed on a dry weight basis.",
        "Table 2. Linalool (mg/g DW) FR0 0.80 ± 0.04 FR30 1.04 ± 0.05 (mean ± SD, n = 4). "
        "Table 3. Shoot fresh weight (g/plant) FR0 50.0 ± 2.0 FR30 56.0 ± 2.5 (mean ± SD, n = 4). "
        "Control essential oil contained linalool 50.1% and eugenol 14.2% of total peak area.",
    ],
    "fx:p2": [
        "Supplemental far-red lighting and volatile terpenes of sweet basil. Plants of Ocimum basilicum 'Genovese' "
        "were grown in growth chambers on nutrient film technique. Treatments were 0 and 40 umol m-2 s-1 far-red "
        "added to 220 umol m-2 s-1 white light. Chambers were the experimental units (n = 3 chambers).",
        "Identification used retention indices and reference standards; an internal standard was used. "
        "All detected volatiles are listed. Temperature and PPFD were logged and matched between chambers. "
        "The number of plants analysed equalled the number grown. Harvest was before flowering at 30 days. "
        "Volatiles were extracted by steam distillation and expressed per dry weight.",
        "Table 1. Linalool (mg/g DW) 0 FR 0.90 ± 0.05 40 FR 1.12 ± 0.06 (mean ± SD, n = 3). "
        "Shoot fresh weight (g/plant) 0 FR 48.0 ± 3.0 40 FR 52.0 ± 3.0 (mean ± SD, n = 3). "
        "The control oil was dominated by linalool (48.5%) followed by eugenol (15.0%).",
    ],
    "fx:p3": [
        "UV-B pre-harvest treatment raises eugenol but reduces growth of basil. Ocimum basilicum cv. Genovese was "
        "grown in a plant factory on deep flow technique hydroponics. UV-B at 0 or 1.5 kJ m-2 d-1 was applied for "
        "the last 5 days before harvest.",
        "Plants within one chamber were used as replicates (n = 5 plants) and the experiment was not repeated. "
        "All plants grown were analysed. Compounds were identified by library match only. No internal standard was used. "
        "All detected compounds are reported. Leaf temperature was not reported. Harvest was at the vegetative stage. "
        "Essential oil was obtained by steam distillation and expressed on a dry weight basis.",
        "Table 2. Eugenol (mg/g DW) UV0 0.20 ± 0.02 UV1.5 0.30 ± 0.03 (mean ± SD, n = 5). "
        "Shoot fresh weight (g/plant) UV0 52.0 ± 2.0 UV1.5 45.0 ± 2.0 (mean ± SD, n = 5). "
        "Control oil: linalool 49.0% and eugenol 16.0% of total peak area.",
    ],
    "fx:p4": ["Drying temperature changes aroma retention of basil leaves. Only post-harvest drying was manipulated."],
}


def _screen(key, s3="NO", s5="TREATMENT", s3_quote=None):
    p = PUBLICATIONS[key]
    abs_ = p["abstract"]
    first = abs_.split(". ")[0] + "."
    out = [A("S1", "YES", first), A("S2", "YES", abs_.split(". ")[-1]),
           A("S4", None, first, value=first)]
    if s3 == "YES":
        out.append(A("S3", "YES", s3_quote))
    else:
        out.append(A("S3", "NO", first))
    out.append(A("S5", s5, first))
    return {"answers": out}


SCREEN_DRAFTS = {
    "fx:p1": _screen("fx:p1"),
    "fx:p2": _screen("fx:p2"),
    "fx:p3": _screen("fx:p3"),
    "fx:p4": _screen("fx:p4", s3="YES",
                     s3_quote="Only post-harvest drying was manipulated and volatile retention was measured."),
}

CHEMOTYPE_DRAFT = {
    "publication_answers": [
        A("S4", None, "Plants of Ocimum basilicum cv. Genovese were grown in a greenhouse under standard practice.",
          1, value="Ocimum basilicum cv. Genovese")],
    "experiments": [{"label": "Genovese", "answers": [
        A("V1", None, "Plants of Ocimum basilicum cv. Genovese were grown", 1, value="Genovese"),
        A("V2", None, "Linalool 52.3", 2, value=52.3, unit="%", item={"outcome": "linalool"}),
        A("V2", None, "Eugenol 12.1", 2, value=12.1, unit="%", item={"outcome": "eugenol"}),
        A("V2", None, "1,8-Cineole 7.4", 2, value=7.4, unit="%", item={"outcome": "1,8-cineole"}),
        A("V2N", "estragole", "Estragole nd.", 2),
        A("O2", "STEAM_DISTILLATION", "The oil was obtained by hydrodistillation", 2),
        A("O3", "RELATIVE", "quantified as relative peak area", 2),
    ]}],
}


def _exp_common(page_design, page_results, *, s8, s9_quote, r1, r1_quote, r6, r6_quote, r6b, r6b_quote,
                r3, r3_quote, r4, r4_quote, r7, r7_quote, v13_quote, o4_quote, o2_quote, ctrl_quote,
                v2_lin, v2_eug, v2_lin_quote, v2_eug_quote):
    return [
        A("S7", "VEGETATIVE", v13_quote, page_design),
        A("S8", s8, s9_quote, 1), A("S9", "PLANT_FACTORY_CHAMBER", s9_quote, 1),
        A("E2", "SINGLE" if r6 == "NO" else "REPEAT", r6_quote, page_design),
        A("E5", "YES", ctrl_quote, page_results), A("E6", "YES", ctrl_quote, page_results),
        A("E7", "NO", ctrl_quote, page_results), A("E8", "NO", ctrl_quote, page_results),
        A("V1", None, s9_quote, 1, value="Genovese"),
        A("V2", None, v2_lin_quote, page_results, value=v2_lin, unit="%", item={"outcome": "linalool"}),
        A("V2", None, v2_eug_quote, page_results, value=v2_eug, unit="%", item={"outcome": "eugenol"}),
        A("V13", "VEGETATIVE", v13_quote, page_design),
        A("O1", "MULTIPLE", ctrl_quote, page_results), A("O2", "STEAM_DISTILLATION", o2_quote, page_design),
        A("O3", "ABSOLUTE", o4_quote, page_design), A("O4", "DW", o4_quote, page_design),
        A("O6", "WHOLE_SHOOT", ctrl_quote, page_results), A("O8", "BOTH", ctrl_quote, page_results),
        A("R1", r1, r1_quote, page_design), A("R2"),  # R2는 _fix가 논문별로 채운다
        A("R3", r3, r3_quote, page_design), A("R4", r4, r4_quote, page_design),
        A("R5"),  # R5는 _fix가 논문별로 채운다
        A("R6", r6, r6_quote, page_design), A("R6b", r6b, r6b_quote, page_design),
        A("R7", r7, r7_quote, page_design),
    ]


def _fix(answers, overrides):
    """R2·R5는 논문마다 인용문이 달라 여기서 채운다."""
    out = []
    for a in answers:
        if a["question_id"] in overrides:
            out.append(overrides[a["question_id"]])
        else:
            out.append(a)
    return out


def _y(factor, outcome, ctrl, trt, cval, tval, csd, tsd, n, quote, page, basis):
    out = []
    for role, lvl, m, sd in (("CONTROL", ctrl, cval, csd), ("TREATMENT", trt, tval, tsd)):
        it = {"factor": factor, "level": lvl, "role": role, "outcome": outcome, "basis": basis}
        out += [A("Y1", None, quote, page, value=m, unit="mean", item=it),
                A("Y2", None, quote, page, value=sd, unit="SD", item=it),
                A("Y3", None, quote, page, value=n, unit="n", item=it)]
    return out


P1_ROWS = ("Linalool (mg/g DW) FR0 0.80 ± 0.04 FR30 1.04 ± 0.05 (mean ± SD, n = 4)",
           "Shoot fresh weight (g/plant) FR0 50.0 ± 2.0 FR30 56.0 ± 2.5 (mean ± SD, n = 4)")
P2_ROWS = ("Linalool (mg/g DW) 0 FR 0.90 ± 0.05 40 FR 1.12 ± 0.06 (mean ± SD, n = 3)",
           "Shoot fresh weight (g/plant) 0 FR 48.0 ± 3.0 40 FR 52.0 ± 3.0 (mean ± SD, n = 3)")
P3_ROWS = ("Eugenol (mg/g DW) UV0 0.20 ± 0.02 UV1.5 0.30 ± 0.03 (mean ± SD, n = 5)",
           "Shoot fresh weight (g/plant) UV0 52.0 ± 2.0 UV1.5 45.0 ± 2.0 (mean ± SD, n = 5)")

P1_EXP = _fix(_exp_common(
    2, 3, s8="HYDRO_DFT",
    s9_quote="Ocimum basilicum cv. Genovese was grown in a plant factory using deep flow technique hydroponics.",
    r1="MISMATCH", r1_quote="Each treatment occupied one chamber and plants were the statistical replicates (n = 4 plants).",
    r6="YES", r6_quote="The experiment was repeated twice with treatments swapped between chambers.",
    r6b="YES", r6b_quote="The experiment was repeated twice with treatments swapped between chambers.",
    r3="STANDARD_OR_RI", r3_quote="Compounds were identified with authentic standards",
    r4="YES", r4_quote="quantified with an internal standard",
    r7="MATCHED_MEASURED", r7_quote="Air temperature and leaf temperature were measured and did not differ between treatments.",
    v13_quote="Plants were harvested at the vegetative stage 35 days after transplanting.",
    o4_quote="expressed on a dry weight basis", o2_quote="Essential oil was obtained by steam distillation",
    ctrl_quote=P1_ROWS[0], v2_lin=50.1, v2_eug=14.2,
    v2_lin_quote="linalool 50.1%", v2_eug_quote="eugenol 14.2%"), {
    "R2": A("R2", "SAME_OR_EXPLAINED", "All plants grown were analysed.", 2),
    "R5": A("R5", "ALL", "All detected compounds are reported.", 2)}) + [
    A("V9", None, "white LED (FR0)", 1, value=0, unit="umol m-2 s-1",
      item={"factor": "LIGHT_QUALITY", "level": "0", "role": "CONTROL"}),
    A("V9", None, "far-red at 30 umol m-2 s-1 (FR30)", 1, value=30, unit="umol m-2 s-1",
      item={"factor": "LIGHT_QUALITY", "level": "30", "role": "TREATMENT"}),
    A("V10", None, "white LED (FR0)", 1, value="white LED without far-red"),
    A("V11", "WHOLE_PERIOD", "Two light treatments were compared", 1),
] + _y("LIGHT_QUALITY", "linalool", "0", "30", 0.80, 1.04, 0.04, 0.05, 4, P1_ROWS[0], 3, "DW") \
  + _y("LIGHT_QUALITY", "FRESH_WEIGHT", "0", "30", 50.0, 56.0, 2.0, 2.5, 4, P1_ROWS[1], 3, None)

P2_EXP = _fix(_exp_common(
    2, 3, s8="HYDRO_NFT",
    s9_quote="Plants of Ocimum basilicum 'Genovese' were grown in growth chambers on nutrient film technique.",
    r1="MATCH", r1_quote="Chambers were the experimental units (n = 3 chambers).",
    r6="NO", r6_quote="Chambers were the experimental units (n = 3 chambers).",
    r6b="NOT_APPLICABLE", r6b_quote="Chambers were the experimental units (n = 3 chambers).",
    r3="STANDARD_OR_RI", r3_quote="Identification used retention indices and reference standards",
    r4="YES", r4_quote="an internal standard was used",
    r7="MATCHED_MEASURED", r7_quote="Temperature and PPFD were logged and matched between chambers.",
    v13_quote="Harvest was before flowering at 30 days.",
    o4_quote="expressed per dry weight", o2_quote="Volatiles were extracted by steam distillation",
    ctrl_quote=P2_ROWS[0], v2_lin=48.5, v2_eug=15.0,
    v2_lin_quote="dominated by linalool (48.5%)", v2_eug_quote="followed by eugenol (15.0%)"), {
    "R2": A("R2", "SAME_OR_EXPLAINED", "The number of plants analysed equalled the number grown.", 2),
    "R5": A("R5", "ALL", "All detected volatiles are listed.", 2)}) + [
    A("V9", None, "Treatments were 0 and 40 umol m-2 s-1 far-red", 1, value=0, unit="umol m-2 s-1",
      item={"factor": "LIGHT_QUALITY", "level": "0", "role": "CONTROL"}),
    A("V9", None, "Treatments were 0 and 40 umol m-2 s-1 far-red", 1, value=40, unit="umol m-2 s-1",
      item={"factor": "LIGHT_QUALITY", "level": "40", "role": "TREATMENT"}),
] + _y("LIGHT_QUALITY", "linalool", "0", "40", 0.90, 1.12, 0.05, 0.06, 3, P2_ROWS[0], 3, "DW") \
  + _y("LIGHT_QUALITY", "FRESH_WEIGHT", "0", "40", 48.0, 52.0, 3.0, 3.0, 3, P2_ROWS[1], 3, None)

P3_EXP = _fix(_exp_common(
    2, 3, s8="HYDRO_DFT",
    s9_quote="Ocimum basilicum cv. Genovese was grown in a plant factory on deep flow technique hydroponics.",
    r1="MISMATCH", r1_quote="Plants within one chamber were used as replicates (n = 5 plants)",
    r6="NO", r6_quote="the experiment was not repeated",
    r6b="NOT_APPLICABLE", r6b_quote="the experiment was not repeated",
    r3="LIBRARY_ONLY", r3_quote="Compounds were identified by library match only.",
    r4="NO", r4_quote="No internal standard was used.",
    r7="DIFFERENT_OR_NOT_REPORTED", r7_quote="Leaf temperature was not reported.",
    v13_quote="Harvest was at the vegetative stage.",
    o4_quote="expressed on a dry weight basis", o2_quote="Essential oil was obtained by steam distillation",
    ctrl_quote=P3_ROWS[0], v2_lin=49.0, v2_eug=16.0,
    v2_lin_quote="linalool 49.0%", v2_eug_quote="eugenol 16.0%"), {
    "R2": A("R2", "SAME_OR_EXPLAINED", "All plants grown were analysed.", 2),
    "R5": A("R5", "ALL", "All detected compounds are reported.", 2)}) + [
    A("V9", None, "UV-B at 0 or 1.5 kJ m-2 d-1", 1, value=0, unit="kJ m-2 d-1",
      item={"factor": "UV", "level": "0", "role": "CONTROL"}),
    A("V9", None, "UV-B at 0 or 1.5 kJ m-2 d-1", 1, value=1.5, unit="kJ m-2 d-1",
      item={"factor": "UV", "level": "1.5", "role": "TREATMENT"}),
    A("V11", "PRE_HARVEST_SHORT", "was applied for the last 5 days before harvest", 1),
] + _y("UV", "eugenol", "0", "1.5", 0.20, 0.30, 0.02, 0.03, 5, P3_ROWS[0], 3, "DW") \
  + _y("UV", "FRESH_WEIGHT", "0", "1.5", 52.0, 45.0, 2.0, 2.0, 5, P3_ROWS[1], 3, None)


def _pub_answers(key, s4_quote, page=1):
    return [A("E1", "UNCLEAR", unclear_kind="NOT_STATED"),
            A("E3", "NO", s4_quote, page),
            A("S4", None, s4_quote, page, value=s4_quote)]


EXTRACT_DRAFTS = {
    "fx:p1": {"publication_answers": _pub_answers("fx:p1", "Ocimum basilicum cv. Genovese was grown in a plant factory"),
              "experiments": [{"label": "Exp 1", "answers": P1_EXP}]},
    "fx:p2": {"publication_answers": _pub_answers("fx:p2", "Plants of Ocimum basilicum 'Genovese'"),
              "experiments": [{"label": "Exp 1", "answers": P2_EXP}]},
    "fx:p3": {"publication_answers": _pub_answers("fx:p3", "Ocimum basilicum cv. Genovese was"),
              "experiments": [{"label": "Exp 1", "answers": P3_EXP}]},
}


def registry():
    reg = {}
    for k, d in SCREEN_DRAFTS.items():
        reg[("screen", k)] = d
    reg[("extract", "fx:chem")] = CHEMOTYPE_DRAFT
    for k, d in EXTRACT_DRAFTS.items():
        reg[("extract", k)] = d
    return reg


FORM = {
    "project_id": "PRJ-FIXTURE",
    "crop_profile_id": "OCIMUM_BASILICUM__GENOVESE",
    "candidate_cultivars": ["Genovese"],
    "target_aroma": {"target_type": "COMPONENT_SPEC", "basis": "RELATIVE", "compounds": [
        {"compound_id": "linalool", "target_pct": 55.0},
        {"compound_id": "eugenol", "target_pct": 14.0},
        {"compound_id": "eucalyptol", "target_pct": 7.0},
        {"compound_id": "estragole", "target_pct": 0.5}]},
    "yield_floor_g_per_plant": 40.0,
    "objective_weights": {"aroma_proximity": 0.6, "yield": 0.4},
    "lab_control_ranges": [
        {"variable": "ppfd", "lo": 150, "hi": 400, "unit": "umol_m2_s", "granularity": "shelf"},
        {"variable": "far_red_ratio", "lo": 0.0, "hi": 0.3, "unit": "ratio", "granularity": "shelf"},
        {"variable": "ec", "lo": 1.0, "hi": 2.5, "unit": "mS_per_cm", "granularity": "tank_group"}],
    "acceptance": {"aroma_distance_max": 0.5, "intensity_min_ratio": 0.8, "yield_min_g_per_plant": 40.0},
}
