"""질문 카탈로그 데이터 `basil-screening-2.1` (docs/criteria/basil_screening_v2.md를 데이터로 옮긴 것).

명세 0.5 AG30: 카탈로그는 작물 프로파일 데이터다. 여기 있는 성분명·화학형·용어 목록은 바질 프로파일 데이터이며
`herb_ai/` 코드 상수가 아니다(이 스크립트는 연구 기록용이다).
답 값은 영문 코드로 저장하고, 문서에는 한국어 이름을 쓴다.
"""
CATALOG_VERSION = "basil-screening-2.1"

YN = ["yes", "no", "unclear"]
KO = {"yes": "예", "no": "아니오", "unclear": "불명확"}

QUESTIONS = {
    # ① 1차 선별
    "S1": {"type": "choice", "options": YN, "text": "대상 식물이 Ocimum 속인가?"},
    "S2": {"type": "choice", "options": YN, "text": "정유, 향 성분, 생육량 가운데 하나 이상을 측정했는가?"},
    "S3": {"type": "choice", "options": ["yes", "no"], "text": "수확 후 처리(건조, 저장, 가공)만 조작한 연구인가?"},
    "S4": {"type": "value", "text": "종과 품종명은 무엇인가?"},
    "S5": {"type": "choice", "options": ["treatment_experiment", "observational", "review_meta", "method_mechanism",
                                         "other", "unclear"], "text": "연구 유형은 무엇인가?"},
    "S6": {"type": "list", "options": ["light_intensity", "light_quality", "photoperiod", "UV", "temperature",
                                       "humidity", "CO2", "EC_nutrient_concentration", "individual_nutrient",
                                       "irrigation_drought", "salinity", "elicitor", "biostimulant", "microbe",
                                       "planting_density", "pinching_harvest_method", "other"],
           "text": "조작한 요인은 무엇인가?"},
    "S7": {"type": "choice", "options": ["microgreen_sprout", "adult_vegetative", "incl_flowering", "unclear"],
           "text": "재배 대상의 생육 단계는?"},
    "S8": {"type": "choice", "options": ["hydroponic_NFT", "hydroponic_DFT", "hydroponic_other", "substrate",
                                         "pot_soil", "field_soil", "unclear"], "text": "재배 방식은?"},
    "S9": {"type": "choice", "options": ["plant_factory_growth_chamber", "greenhouse", "field", "unclear"],
           "text": "시설 유형은?"},
    # ② 원문 적격성
    "E1": {"type": "value", "text": "독립 실험 수"},
    "E2": {"type": "choice", "options": ["repeat", "separate", "single"], "text": "실험들은 반복인가 별개 실험인가"},
    "E3": {"type": "choice", "options": YN, "text": "다른 출판물과 데이터가 겹치는가"},
    "E4": {"type": "auto", "text": "철회·정정(Crossref 자동 조회, 에이전트가 답하지 않음)"},
    "E5": {"type": "choice", "options": ["yes", "no"], "text": "처리별 평균값이 수치로 있는가"},
    "E6": {"type": "choice", "options": ["yes", "no"], "text": "n과 분산이 있는가 + n의 단위"},
    "E7": {"type": "choice", "options": ["yes", "no"], "text": "수치 없이 그림만 있는가"},
    "E8": {"type": "choice", "options": ["yes", "no"], "text": "'유의차 없음' 같은 문장만 있는가"},
    # ③ 바질 특이 변수
    **{q: {"type": "value", "text": t} for q, t in {
        "V1": "품종명 또는 계통명", "V2": "대조구 정유 주성분 1~3개와 함량(%)",
        "V5": "광 조건(PPFD, 광주기, 광원)", "V6": "주간·야간 기온, 상대습도, CO2",
        "V7": "양액 EC, pH, 조성", "V8": "재식밀도와 용기 크기", "V9": "처리 요인별 수준과 단위",
        "V10": "대조구", "V11": "처리 기간과 시작 시점", "V13": "수확 시점과 생육 단계",
        "V14": "수확 시각 보고 여부", "V15": "분석 전 시료 처리", "V16": "다회 수확 차수"}.items()},
    "V3": {"type": "computed", "text": "화학형(규칙표가 V2로 계산)"},
    "V4": {"type": "choice", "options": ["green", "purple", "unclear"], "text": "잎 색"},
    "V12": {"type": "choice", "options": ["yes", "no", "not_applicable"], "text": "요인 실험 배치·상호작용 보고"},
    # ④ 결과 측정
    "O1": {"type": "list", "options": ["essential_oil_total", "individual_compounds", "sensory", "none"],
           "text": "무엇을 측정했는가(향)"},
    "O2": {"type": "choice", "options": ["hydrodistillation", "solvent_extraction", "headspace", "other",
                                         "not_applicable"], "text": "추출·포집 방법"},
    "O3": {"type": "choice", "options": ["absolute", "relative_area_percent", "oil_yield", "not_applicable"],
           "text": "정량 방식"},
    "O4": {"type": "choice", "options": ["per_fresh_weight", "per_dry_weight", "per_plant", "per_area",
                                         "not_applicable"], "text": "함량 기준"},
    "O5": {"type": "list", "options": ["fresh_weight", "dry_weight", "leaf_area", "height_branches",
                                       "marketable_yield", "none"], "text": "생육 지표"},
    "O6": {"type": "choice", "options": ["whole_shoot", "leaves_per_plant", "per_area", "not_applicable"],
           "text": "생육 측정 범위"},
    "O7": {"type": "list", "options": ["bolting", "tipburn", "leaf_color", "leaf_size", "shelf_life", "none"],
           "text": "상품성 지표"},
    "O8": {"type": "choice", "options": ["both", "aroma_only", "growth_only"], "text": "향과 생육 동시 측정"},
    # ⑤ 신뢰도
    "R1": {"type": "choice", "options": ["matches_independent_unit", "pseudo_replication", "unclear"],
           "text": "통계 반복 단위"},
    "R2": {"type": "choice", "options": ["same_or_reason", "not_reported", "differs_no_reason"],
           "text": "재배·분석 개체 수 일치"},
    "R3": {"type": "choice", "options": ["standards_or_RI_and_library", "library_only", "not_described",
                                         "not_applicable"], "text": "성분 동정 근거"},
    "R4": {"type": "choice", "options": ["yes", "no", "not_applicable"], "text": "내부표준"},
    "R5": {"type": "choice", "options": ["all", "partial_with_criteria", "partial_no_criteria", "not_applicable"],
           "text": "검출 성분 전체 보고"},
    "R6": {"type": "choice", "options": ["yes", "no"], "text": "시기를 달리한 반복(재현)"},
    "R6b": {"type": "choice", "options": ["yes", "no", "not_applicable"], "text": "반복 때 챔버 교대"},
    "R7": {"type": "choice", "options": ["matched_measured", "described_only", "differs_or_not_reported"],
           "text": "처리 외 조건 동일 근거"},
    "R8": {"type": "choice", "options": ["blind", "not_blind_or_not_reported", "not_applicable"],
           "text": "관능 평가 맹검"},
}

# 목표·주의 성분(바질 프로파일 데이터, 질문표 ④)
TARGET_COMPOUNDS = ["essential_oil_total", "linalool", "eugenol", "1,8-cineole", "methyl_cinnamate"]
CAUTION_COMPOUNDS = ["methyl_eugenol", "estragole"]
CHEMOTYPE_COMPOUNDS = {  # V3 화학형 이름 ← 주성분
    "linalool": "리날룰형", "estragole": "메틸차비콜(에스트라골)형", "eugenol": "유제놀형",
    "methyl_cinnamate": "메틸신나메이트형", "citral": "시트랄형",
}
COMPOUND_SYNONYMS = {
    "linalool": ["linalool", "linalol", "β-linalool", "(r)-linalool", "(-)-linalool", "l-linalool"],
    "estragole": ["estragole", "methyl chavicol", "methylchavicol", "estragol"],
    "eugenol": ["eugenol"],
    "methyl_eugenol": ["methyl eugenol", "methyleugenol", "eugenol methyl ether"],
    "1,8-cineole": ["1,8-cineole", "1,8-cineol", "eucalyptol", "cineole"],
    "methyl_cinnamate": ["methyl cinnamate", "methyl (e)-cinnamate", "(e)-methyl cinnamate", "methyl-cinnamate"],
    "citral": ["citral", "geranial", "neral"],
    "trans_alpha_bergamotene": ["α-bergamotene", "trans-α-bergamotene", "alpha-bergamotene", "(e)-α-bergamotene"],
}
