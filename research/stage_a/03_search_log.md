# 3번 검색과 1차 선별 기록

> **연구원 검수 대기(미검수 초안).** 에이전트1 역할(Claude)이 답하고 Python 규칙표가 계산한 결과다. 수치·임계값은 모두 예시값이며, 연구원 검수로 결과가 바뀔 수 있다.

- 실행일: 2026-12-11 · 질문 카탈로그 `basil-screening-2.1` · 규칙표 `stage-a-rules-0.1(예시값)`
- 재현: `python research/stage_a/scripts/s01_search.py` → 에이전트1 답(S1~S9) → `s03_screen_apply.py <답 파일>`

## 1. 검색

검색 범위(기본안, 검수 질문 Q-S1): 제목에 *Ocimum* 또는 basil이 있고, 제목·초록에 (요인 용어) AND (결과 용어) AND (실내·시설 재배 용어)가 있는 학술 논문. 질문표 ⑦의 기본 검색 범위(Web of Science·Scopus 등, 시설 제한 없음)보다 좁다. 이 세션에서 쓸 수 있는 검색원이 OpenAlex·PubMed·Europe PMC뿐이고, 연구실 시험 시설과 가까운 문헌을 먼저 보려는 시범 범위다.

| 검색원 | 검색식 ID | 건수 | 비고 |
|---|---|---|---|
| OpenAlex | Q-BROAD(참고, 선별 안 함) | 2641 |  |
| OpenAlex | Q-LIGHT | 124 |  |
| OpenAlex | Q-NUTRIENT | 184 |  |
| OpenAlex | Q-STRESS | 134 |  |
| OpenAlex | Q-OTHER | 139 |  |
| PubMed | Q-PUBMED | 82 |  |
| Europe PMC | Q-EPMC | 실패 | 검색 서비스 응답 없음(503 등). 보완 검색 미실시 |

중복 제거 뒤 후보 **386편**(초록 있음 329편). PubMed에서만 찾은 논문 5편을 OpenAlex 메타데이터로 보충

검색식 원문(OpenAlex filter, PubMed term)은 `03_search_runs.json`에 그대로 있다.

## 2. 1차 선별(제목·초록)

에이전트1이 논문마다 S1~S9에 답하고 답마다 제목·초록 인용문을 붙였다. Python이 인용문을 제목·초록과 자동 대조했다.

- 답 3476개 중 검증 통과 3474개. 인용 불일치 1개, 인용 누락 1개는 무효로 표시하고 다시 추출했다(재추출 2개 모두 통과, 무효 기록도 `03_screening.jsonl`에 남김).

### 규칙표(예시, 질문표 ①)

| 순서 | 조건 | 판정 |
|---|---|---|
| 1 | S1 = 아니오 | 제외 |
| 2 | S2 = 아니오 | 제외 |
| 3 | S3 = 예 | 제외 |
| 4 | S5 = 처리 실험 | 포함(본 근거) |
| 5 | S5 = 종설·메타분석 | 참고(인용 추적 태그) |
| 6 | S5 = 관측, 분석법·기전 | 참고(참고 태그) |
| 7 | S5 = 기타 | 참고(연구원 확인 태그, 예시 규칙) |
| 8 | S5 = 불명확, 또는 S1·S2 불명확 | 포함 + 원문 확인 태그(불명확은 제외 사유가 아니다) |
| 9 | S7 = 마이크로그린 | 마이크로그린 범위 태그 |

### 결과

| 판정 | 편수 |
|---|---|
| 포함 | 343 |
| 참고 | 19 |
| 제외 | 24 |

포함 가운데 오픈 액세스 268편.

| S5 연구 유형 | 편수 |
|---|---|
| 처리 실험 | 339 |
| 관측 | 11 |
| 분석법·기전 | 8 |
| 기타 | 11 |
| 종설·메타분석 | 4 |
| 불명확 | 13 |

| 포함 논문의 S9 시설 | 편수 |
|---|---|
| 불명확 | 154 |
| 온실 | 124 |
| 식물공장·생장상 | 63 |
| 노지 | 2 |

| 포함 논문의 S6 요인(중복 계산) | 편수 |
|---|---|
| 기타 | 169 |
| light_quality | 52 |
| individual_nutrient | 50 |
| salinity | 46 |
| light_intensity | 29 |
| irrigation_drought | 22 |
| EC_nutrient_concentration | 20 |
| microbe | 20 |
| biostimulant | 19 |
| UV | 13 |
| photoperiod | 13 |
| temperature | 12 |
| planting_density | 11 |
| elicitor | 10 |
| CO2 | 5 |
| pinching_harvest_method | 5 |
| humidity | 1 |

태그: 참고 15, 원문 확인(S2 불명확) 27, 기타(연구원 확인) 4, 원문 확인(S5 불명확) 13, 마이크로그린 범위 12

### 제외·참고 논문

| 판정 | 사유·태그 | 연도 | 제목 | DOI |
|---|---|---|---|---|
| 제외 | S2=아니오(정유·향·생육 미측정) | 2024 | A Curriculum Learning Approach to Classify Nitrogen Concentration in Greenhouse Basil Plan | 10.1109/access.2024.3367614 |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2026 | A review: Soil versus hydroponic cultivation of Ocimum sanctum L. implications for pharmac | 10.33545/26647222.2026.v8.i1a.288 |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2026 | Allelopathic Potential of Sweet Basil Ocimum basilicum L.) and their allelopathic effect o | W7225923098 |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2019 | Azadirachta indica and Ocimum sanctum leaf extracts alleviate arsenic toxicity by reducing | 10.1007/s12298-019-00730-z |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2019 | CHLOROPHYLL FLUORESCENCE OF BASIL PLANTS CULTIVATED IN A HYDROPONIC SYSTEM USING TREATED D | 10.1590/1809-4430-eng.agric.v39n3p288-293/2019 |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2025 | Design and Implementation of a Small-Scale Hydroponic Chamber for Sustainable Vegetative P | 10.3390/su17198773 |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2023 | Exploiting Pre-Trained Convolutional Neural Networks for the Detection of Nutrient Deficie | 10.3390/s23125407 |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2013 | First Report of Downy Mildew Caused by Peronospora belbahrii on Basil (Ocimum spp.) in Ont | 10.1094/pdis-01-13-0026-pdn |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2013 | First Report of Downy Mildew Caused by Peronospora belbahrii on Sweet Basil (Ocimum basili | 10.1094/pdis-07-13-0759-pdn |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2009 | First Report of Downy Mildew Caused by a Peronospora sp. on Basil in Florida and the Unite | 10.1094/pdis-93-2-0199b |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2021 | First Report of Downy Mildew on Sweet Basil Caused by Peronospora belbahrii in India | 10.1094/pdis-03-21-0621-pdn |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2022 | Inhibition of anthracnose symptoms in common bean by treatment of seeds with essential oil | 10.1007/s10658-022-02525-7 |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2011 | Nutrient Supply and Fertilization of Basil | W2184067974 |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2026 | Optimizing Basil (Ocimum basilicum L.) Production in Controlled Environment Agriculture Th | 10.3390/horticulturae12121532 |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2021 | Overview of Multiple Applications of Basil Species and Cultivars and the Effects of Produc | 10.3390/su132011332 |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2022 | Pathological and physiological studies of Downy Mildew of Basil (Ocimum basilicum) Caused  | 10.21608/bjas.2022.251253 |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2013 | Purple versus green‐leafed Ocimum basilicum: Which differences occur with regard to photos | 10.1002/jpln.201200626 |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2011 | RESPONSE OF DIFFERENT BASIL CULTIVARS TO NITROGEN AND POTASSIUM FERTILIZATION: TOTAL AND M | W1990285896 |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2020 | Soil Amendment with Biosolids and Inorganic Fertilizers: Effects on Biochemical Properties | 10.3390/agronomy10081117 |
| 제외 | S3=예(수확 후 처리만 조작) | 2007 | Sweet Basil (Ocimum basilicum) Extracts Obtained by Supercritical Fluid Extraction (SFE):  | 10.1007/s11947-007-0030-1 |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2017 | The Eﬀect of Methyl Jasmonate on the Expression of Phenylalanine Ammonia Lyase and Eugenol | 10.62550/em163167 |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2023 | The Potassium Phosphite-Based Fungicide Canon Controls Basil Downy Mildew Under Greenhouse | 10.1094/php-07-23-0062-rs |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2012 | The Relationship between Energy Inputs and Crop Yield in Greenhouse Basil Production | W2153673395 |
| 제외 | S2=아니오(정유·향·생육 미측정) | 2018 | The effect of drought stress on the expression of genes encoding phenylalanine ammonia lya | 10.22103/jab.2018.2018 |
| 참고 | 참고 | 2013 | Agronomic performance and essential oil composition of Ocimum basilicum L.: Effect of geno | 10.36253/ahsc-18410 |
| 참고 | 참고 | 2017 | Analysis and Modeling of Yield, CO2 Emissions, and Energy for Basil Production in Iran usi | 10.22004/ag.econ.262625 |
| 참고 | 참고 | 2026 | Assessing Growth Performance, Herbal Yield, and Secondary Metabolite Content in Thai Holy  | 10.3390/horticulturae12040483 |
| 참고 | 기타(연구원 확인); 원문 확인(S2 불명확) | 2020 | Behavioral response of the greenhouse whitefly (Trialeurodes vaporariorum) to plant volati | 10.1007/s00049-020-00327-z |
| 참고 | 참고 | 1990 | CHANGES IN THE ESSENTIAL OILS AND TRICHOME DENSITY OF OCIMUM BASILICUM L. | 10.21273/hortsci.25.9.1165e |
| 참고 | 참고 | 2025 | Características produtivas e químicas de duas espécies de plantas bioativas: Cymbopogom ma | 10.70151/jsw2ct05 |
| 참고 | 참고 | 1997 | Chemical Characterization of Basil (Ocimum spp.) Germplasm from Brazil | 10.21273/hortsci.32.3.464b |
| 참고 | 기타(연구원 확인); 원문 확인(S2 불명확) | 2011 | Energy input–output analysis and application of artificial neural networks for predicting  | 10.1016/j.energy.2011.11.055 |
| 참고 | 참고 | 2022 | Estimation of Morphological Features and Essential Oil Content of Basils (Ocimum basilicum | 10.3390/plants11141896 |
| 참고 | 참고 | 2016 | Growth tracking of basil by proximal remote sensing of chlorophyll fluorescence in growth  | 10.1016/j.compag.2016.08.004 |
| 참고 | 참고; 마이크로그린 범위 | 2024 | Non-destructive Detection of Growth and Quality in Basil Seedlings Grown in a Plant Factor | 10.11628/ksppe.2024.27.6.551 |
| 참고 | 참고 | 2021 | Optimization of sweet basil harvest time and cultivar characterization using near‐infrared | 10.1002/jsfa.11679 |
| 참고 | 기타(연구원 확인) | 2026 | Protocol for the Evaluation of the Effectiveness of Each Growing Cycle and Process from Qu | W7215587021 |
| 참고 | 참고; 원문 확인(S2 불명확) | 2016 | Remote detection of light tolerance in Basil through frequency and transient analysis of l | 10.1016/j.compag.2016.06.002 |
| 참고 | 참고; 원문 확인(S2 불명확) | 2014 | Selecting basil genotypes with resistance against downy mildew | 10.1016/j.scienta.2014.09.036 |
| 참고 | 기타(연구원 확인); 원문 확인(S2 불명확) | 2021 | Synthesis and characterization of nanoliposome containing Fe2+ element: A superior nano-fe | 10.1016/j.scienta.2021.110110 |
| 참고 | 참고 | 2025 | Use of low-cost RGB images to estimate nitrogen, chlorophyll, and leaf area status in basi | 10.1080/01904167.2025.2505224 |
| 참고 | 참고 | 2026 | Variations in Environmental Parameters inside a Polyhouse during Two Growing Seasons of Hy | 10.9734/ijecc/2026/v16i75537 |
| 참고 | 참고; 마이크로그린 범위 | 2016 | Yield and quality of basil, Swiss chard, and rocket microgreens grown in a hydroponic syst | 10.1080/01140671.2016.1259642 |

포함 논문 전체 목록과 답은 `03_screening_result.jsonl`, `03_screening.jsonl`에 있다.
