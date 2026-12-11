# 2번 화학형 정리와 실현 가능성 1차 판정(R-F1)

> **연구원 검수 대기(미검수 초안).** 에이전트1 역할(Claude)이 답하고 Python 규칙표가 계산한 결과다. 수치·임계값은 모두 예시값이며, 연구원 검수로 결과가 바뀔 수 있다.

재현: `s02_chemotype_sources.py` → 에이전트1 조성 추출 → `s02_chemotype.py <추출 파일>`

## 1. 문헌 검색

| 검색원 | 검색식(filter) | 건수 | 날짜 |
|---|---|---|---|
| OpenAlex | `title_and_abstract.search:Genovese AND ("essential oil" OR volatile) AND (linalool OR eugenol OR estragole),type:article,is_oa:true` | 21 | 2026-12-11 |
| OpenAlex | `title_and_abstract.search:(chemotype OR chemotypes) AND ("Ocimum basilicum" OR "sweet basil") AND ("essential oil") AND (cultivars OR accessions OR genotypes),type:article,is_oa:true` | 14 | 2026-12-11 |

에이전트1이 제목으로 "스위트바질 품종의 정유 조성을 보고했을 가능성"이 있는 오픈 액세스 논문 8편을 골랐다(선정은 연구원 검수 대상 Q-C1).

| 근거 ID | 연도 | 학술지 | 제목 | 원문 |
|---|---|---|---|---|
| W2737192869 (doi:10.3390/molecules22071221) | 2017 | Molecules | Characterization of Essential Oil Composition in Different Basil Species and Pot | PMC JATS XML |
| W4407413901 (doi:10.3390/plants14040553) | 2025 | Plants | Morphological and Phytochemical Characterization of Old Ligurian Basil Accession | PMC JATS XML |
| W2889714869 (doi:10.15835/nbha47111250) | 2018 | Notulae Botanicae Horti Agrobotanici Cluj-Napoca | Chemical Composition of the Essential Oils of Three Ocimum basilicum L. Cultivar | 원문 없음(허용되지 않은 주소 또는 응답 없음) |
| W4296365560 (doi:10.3390/pr10091893) | 2022 | Processes | Biological Profiling of Essential Oils and Hydrolates of Ocimum basilicum var. G | OA PDF |
| W7163127323 (doi:10.1186/s12870-026-09147-9) | 2026 | BMC Plant Biology | Chemical profiling and chemotypic diversity of basil (Ocimum basilicum L.) genot | PMC JATS XML — 품종별 조성 수치가 보충 자료·그림에만 있어 추출 없음 |
| W4220728452 (doi:10.3390/agronomy12040825) | 2022 | Agronomy | Essential Oil Composition and Antioxidant and Antifungal Activities of Two Varie | OA PDF |
| W3157600179 (doi:10.2478/hepo-2020-0021) | 2020 | Herba Polonica | Effect of irrigation on the production and volatile compounds of sweet basil cul | 원문 없음(허용되지 않은 주소 또는 응답 없음) |
| W3133695592 (doi:10.3389/fpls.2021.623314) | 2021 | Frontiers in Plant Science | Narrowband Blue and Red LED Supplements Impact Key Flavor Volatiles in Hydroponi | PMC JATS XML — 품종별 조성 수치가 보충 자료·그림에만 있어 추출 없음 |

## 2. 시료별 조성과 화학형(V3, 규칙표 계산)

V3 규칙(예시): 대조구 주성분 1위가 2위의 2배 이상이면 1위 성분형, 아니면 1위·2위 두 성분 혼합형. 값은 원문 표의 수치이고 인용문·위치는 `02_chemotype_answers.jsonl`에 있다(Python 인용 대조 불일치 0건).

| 근거 ID#시료 | 품종(원문) | 원문이 제노베제로 부름 | 추출·정량 | 재배 | 상위 성분(%) | V3 |
|---|---|---|---|---|---|---|
| W2737192869#‘Ohře’ PC 1 | Ohře | no | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | linalool 33.47, methyl_eugenol 17.61, eugenol 8.19 | 리날룰-메틸유제놀형 |
| W2737192869#‘Ohře’ PC 2 | Ohře | no | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | linalool 31.29, methyl_eugenol 19.94, eugenol 11.45 | 리날룰-메틸유제놀형 |
| W2737192869#‘Ohře’ PC 3 | Ohře | no | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | methyl_eugenol 42.17, linalool 22.74, 1,8-cineole 3.44 | 메틸유제놀-리날룰형 |
| W2737192869#‘Lettuce Leaf’ PC 1 | Lettuce Leaf | no | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | estragole 42.56, methyl_eugenol 10.61, linalool 10.5 | 메틸차비콜(에스트라골)형 |
| W2737192869#‘Lettuce Leaf’ PC 2 | Lettuce Leaf | no | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | estragole 48.28, trans_alpha_bergamotene 10.78, methyl_eugenol 9.24 | 메틸차비콜(에스트라골)형 |
| W2737192869#‘Lettuce Leaf’ PC 3 | Lettuce Leaf | no | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | estragole 39.16, methyl_eugenol 15.45, trans_alpha_bergamotene 9.98 | 메틸차비콜(에스트라골)형 |
| W2737192869#‘Purple Opaal’ PC 1 | Purple Opaal | no | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | methyl_eugenol 54.6, linalool 10.75, δ-Cadinene 5.82 | 메틸유제놀형 |
| W2737192869#‘Purple Opaal’ PC 2 | Purple Opaal | no | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | methyl_eugenol 55.49, linalool 11.59, 1,8-cineole 5.5 | 메틸유제놀형 |
| W2737192869#‘Purple Opaal’ PC 3 | Purple Opaal | no | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | methyl_eugenol 50.3, linalool 3.67, Isocaryophyllene 2.63 | 메틸유제놀형 |
| W2737192869#‘Dark Green’ PC 1 | Dark Green | no | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | methyl_eugenol 35.07, eugenol 14.5, trans_alpha_bergamotene 10.71 | 메틸유제놀형 |
| W2737192869#‘Dark Green’ PC 2 | Dark Green | no | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | methyl_eugenol 27.96, eugenol 18.81, 1,8-cineole 11.7 | 메틸유제놀-유제놀형 |
| W2737192869#‘Dark Green’ PC 3 | Dark Green | no | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | methyl_eugenol 68.18, trans_alpha_bergamotene 7.87, estragole 4.6 | 메틸유제놀형 |
| W2737192869#‘Mammolo Genovese’ PC 1 | Mammolo Genovese | yes | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | methyl_eugenol 36.06, eugenol 26.01, trans_alpha_bergamotene 13.38 | 메틸유제놀-유제놀형 |
| W2737192869#‘Mammolo Genovese’ PC 2 | Mammolo Genovese | yes | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | eugenol 33.5, methyl_eugenol 28.12, trans_alpha_bergamotene 13.11 | 유제놀-메틸유제놀형 |
| W2737192869#‘Mammolo Genovese’ PC 3 | Mammolo Genovese | yes | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | methyl_eugenol 71.89, trans_alpha_bergamotene 8.73, eugenol 4.67 | 메틸유제놀형 |
| W2737192869#‘Mánes’ PC 1 | Mánes | no | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | methyl_eugenol 69.2, eugenol 7.74, β-Farnesene 5.05 | 메틸유제놀형 |
| W2737192869#‘Mánes’ PC 2 | Mánes | no | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | methyl_eugenol 66.49, eugenol 11.81, trans_alpha_bergamotene 5.24 | 메틸유제놀형 |
| W2737192869#‘Mánes’ PC 3 | Mánes | no | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | methyl_eugenol 87.04, β-Farnesene 3.81, trans_alpha_bergamotene 2.04 | 메틸유제놀형 |
| W2737192869#‘Red Rubin’ PC 1 | Red Rubin | no | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | methyl_eugenol 60.95, eugenol 14.8, trans_alpha_bergamotene 9.69 | 메틸유제놀형 |
| W2737192869#‘Red Rubin’ PC 2 | Red Rubin | no | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | methyl_eugenol 59.04, eugenol 12.27, trans_alpha_bergamotene 10.5 | 메틸유제놀형 |
| W2737192869#‘Red Rubin’ PC 3 | Red Rubin | no | other·relative_area_percent | greenhouse pot culture (500 mL pots), po | methyl_eugenol 71.23, trans_alpha_bergamotene 9.15, eugenol 3.67 | 메틸유제놀형 |
| W4407413901#CV1 | CV1 | unclear | headspace·absolute | greenhouse pots (18 cm) with Ligurian so | eugenol 58.502, linalool 32.212, 1,8-cineole 27.905 | 유제놀-리날룰형 |
| W4407413901#CV2 | CV2 | unclear | headspace·absolute | greenhouse pots (18 cm) with Ligurian so | eugenol 32.373, linalool 29.42, 1,8-cineole 16.228 | 유제놀-리날룰형 |
| W4407413901#CV3 | CV3 | unclear | headspace·absolute | greenhouse pots (18 cm) with Ligurian so | eugenol 39.069, linalool 37.789, 1,8-cineole 18.944 | 유제놀-리날룰형 |
| W4407413901#CV4 | CV4 | unclear | headspace·absolute | greenhouse pots (18 cm) with Ligurian so | eugenol 51.415, linalool 38.15, trans_alpha_bergamotene 20.85 | 유제놀-리날룰형 |
| W4407413901#CV5 | CV5 | unclear | headspace·absolute | greenhouse pots (18 cm) with Ligurian so | eugenol 46.784, linalool 40.918, trans_alpha_bergamotene 18.134 | 유제놀-리날룰형 |
| W4407413901#CV6 | CV6 | unclear | headspace·absolute | greenhouse pots (18 cm) with Ligurian so | eugenol 39.753, linalool 22.752, 1,8-cineole 12.295 | 유제놀-리날룰형 |
| W4407413901#CV7 | CV7 | unclear | headspace·absolute | greenhouse pots (18 cm) with Ligurian so | eugenol 39.476, linalool 32.835, trans_alpha_bergamotene 23.711 | 유제놀-리날룰형 |
| W4407413901#CV8 | CV8 | unclear | headspace·absolute | greenhouse pots (18 cm) with Ligurian so | eugenol 44.127, linalool 40.046, trans_alpha_bergamotene 18.463 | 유제놀-리날룰형 |
| W4407413901#CV9 | CV9 | unclear | headspace·absolute | greenhouse pots (18 cm) with Ligurian so | eugenol 44.153, linalool 28.374, 1,8-cineole 15.32 | 유제놀-리날룰형 |
| W4407413901#SL | Genovese Superbo | yes | headspace·absolute | grown in Liguria (greenhouse pots, as fo | eugenol 50.986, linalool 25.019, trans_alpha_bergamotene 19.874 | 유제놀형 |
| W4407413901#SP | Superbo (Genovese Superbo) | yes | headspace·absolute | grown in Piedmont (growing conditions no | methyl_eugenol 54.448, eugenol 37.714, 1,8-cineole 16.965 | 메틸유제놀-유제놀형 |
| W4296365560#OBGEO | O. basilicum var. genovese | yes | other·relative_area_percent | field (experimental plot, Bački Petrovac | linalool 40.5, epi-α-Cadinol (=τ-cadinol) 6.1, β-Elemene 5.3 | 리날룰형 |
| W4296365560#OBMEO | O. basilicum var. minimum | no | other·relative_area_percent | field (experimental plot, Bački Petrovac | linalool 71.5, 1,8-cineole 3.4, estragole 3.1 | 리날룰형 |
| W4220728452#Fino Verde, vegetative stage | Fino Verde | no | hydrodistillation·relative_area_percent | field plot under ambient conditions (Gab | Germacrene D 10.7, linalool 7.65, Bicyclogermacrene 6.07 | Germacrene D-리날룰형 |
| W4220728452#Fino Verde, flowering stage | Fino Verde | no | hydrodistillation·relative_area_percent | field plot under ambient conditions (Gab | linalool 40.1, 1,8-cineole 30.96, Bronyl acetate 5.26 | 리날룰-1,8-시네올형 |
| W4220728452#Genovese, vegetative stage | Genovese | yes | hydrodistillation·relative_area_percent | field plot under ambient conditions (Gab | methyl_cinnamate 15.42, linalool 15.18, α-cadinol 9.83 | 메틸신나메이트-리날룰형 |
| W4220728452#Genovese, flowering stage | Genovese | yes | hydrodistillation·relative_area_percent | field plot under ambient conditions (Gab | methyl_cinnamate 64.69, linalool 12.47, 1,8-cineole 3.69 | 메틸신나메이트형 |

**관찰(에이전트1 서술, 판정 아님).** 원문이 "Genovese"라고 부른 시료의 화학형이 논문마다 다르다: Mammolo Genovese(체코 온실 화분)는 메틸유제놀·유제놀 중심, Genovese(W4220728452, 노지)는 메틸신나메이트 중심, var. genovese(W4296365560, 노지)는 리날룰 중심, 리구리아 재래 계통과 Genovese Superbo(SL)는 유제놀·리날룰 중심이다. 품종 이름만으로 목표 향을 보장할 수 없으므로 0차수 품종 점검(단계안 5~8번)에서 실측해야 한다.

## 3. 표준 목표 초안(예시)

핵심 성분과 가중치(예시): linalool 1.0, eugenol 1.0, 1,8-cineole 0.5, methyl_eugenol 0.5. 목표 비율은 헤드스페이스 SPME 절대 함량(mg/kg)을 핵심 성분 합 기준 비율로 환산한 값의 중앙값이다. 근거 ID: W4407413901#CV1, W4407413901#CV2, W4407413901#CV3, W4407413901#CV4, W4407413901#CV5, W4407413901#CV6, W4407413901#CV7, W4407413901#CV8, W4407413901#CV9, W4407413901#SL.

| 성분 | 목표(핵심 성분 합 기준 %) | 근거 시료 범위 |
|---|---|---|
| linalool | 34.62 | 23.55~39.04 |
| eugenol | 44.57 | 38.18~51.46 |
| 1,8-cineole | 15.92 | 13.94~20.4 |
| methyl_eugenol | 4.89 | 1.55~13.27 |

## 4. 실현 가능성 1차 판정(R-F1만)

규칙(예시): 품종 기준 향에서 검출 한계(상대 함량 0.05% 가정) 미만인 핵심 성분을 목표가 검출 한계의 10배 이상 요구하고, 그 성분을 유도한 근거가 없으면 "어려움". 같은 논문·같은 품종 시료가 여럿이면 성분별 중앙값이고, 시료 과반에서 미검출인 성분은 검출 한계 미만으로 본다(예시). 1차 판정 시점에는 근거 표가 없으므로 유도 근거는 "없음"이다. 2차 판정은 `05_feasibility.md`.

| 근거 ID | 품종 | 시료 수 | V3 | 기준 향(핵심 성분 합 기준 %) | 판정 |
|---|---|---|---|---|---|
| W2737192869 | Dark Green | 3 | 메틸유제놀-유제놀형, 메틸유제놀형 | linalool 13.58, eugenol 22.12, 1,8-cineole 10.81, methyl_eugenol 53.49 | **R-F1 통과(어려움 아님)** |
| W2737192869 | Lettuce Leaf | 3 | 메틸차비콜(에스트라골)형 | linalool 32.66, eugenol 6.04, 1,8-cineole 13.82, methyl_eugenol 40.28 | **R-F1 통과(어려움 아님)** |
| W2737192869 | Mammolo Genovese | 3 | 메틸유제놀-유제놀형, 메틸유제놀형, 유제놀-메틸유제놀형 | linalool 1.73, eugenol 35.68, 1,8-cineole 13.12, methyl_eugenol 49.47 | **R-F1 통과(어려움 아님)** |
| W2737192869 | Mánes | 3 | 메틸유제놀형 | linalool 2.44, eugenol 9.23, 1,8-cineole 5.16, methyl_eugenol 82.51 | **R-F1 통과(어려움 아님)** |
| W2737192869 | Ohře | 3 | 리날룰-메틸유제놀형, 메틸유제놀-리날룰형 | linalool 43.73, eugenol 12.56, 1,8-cineole 9.11, methyl_eugenol 27.86 | **R-F1 통과(어려움 아님)** |
| W2737192869 | Purple Opaal | 3 | 메틸유제놀형 | linalool 14.7, eugenol 5.07, 1,8-cineole 5.54, methyl_eugenol 74.68 | **R-F1 통과(어려움 아님)** |
| W2737192869 | Red Rubin | 3 | 메틸유제놀형 | linalool 2.32, eugenol 15.55, 1,8-cineole 4.34, methyl_eugenol 75.42 | **R-F1 통과(어려움 아님)** |
| W4220728452 | Fino Verde | 2 | Germacrene D-리날룰형, 리날룰-1,8-시네올형 | linalool 77.43, eugenol 0, 1,8-cineole 0, methyl_eugenol 0 | **어려움** |
| W4220728452 | Genovese | 2 | 메틸신나메이트-리날룰형, 메틸신나메이트형 | linalool 73.82, eugenol 0, 1,8-cineole 26.18, methyl_eugenol 0 | **어려움** |
| W4296365560 | O. basilicum var. genovese | 1 | 리날룰형 | linalool 93.75, eugenol 0.69, 1,8-cineole 5.56, methyl_eugenol 0 | **어려움** |
| W4296365560 | O. basilicum var. minimum | 1 | 리날룰형 | linalool 93.96, eugenol 1.58, 1,8-cineole 4.47, methyl_eugenol 0 | **어려움** |
| W4407413901 | CV1 | 1 | 유제놀-리날룰형 | linalool 23.55, eugenol 42.77, 1,8-cineole 20.4, methyl_eugenol 13.27 | **R-F1 통과(어려움 아님)** |
| W4407413901 | CV2 | 1 | 유제놀-리날룰형 | linalool 34.7, eugenol 38.18, 1,8-cineole 19.14, methyl_eugenol 7.98 | **R-F1 통과(어려움 아님)** |
| W4407413901 | CV3 | 1 | 유제놀-리날룰형 | linalool 37.52, eugenol 38.8, 1,8-cineole 18.81, methyl_eugenol 4.87 | **R-F1 통과(어려움 아님)** |
| W4407413901 | CV4 | 1 | 유제놀-리날룰형 | linalool 34.4, eugenol 46.36, 1,8-cineole 14.36, methyl_eugenol 4.88 | **R-F1 통과(어려움 아님)** |
| W4407413901 | CV5 | 1 | 유제놀-리날룰형 | linalool 38.98, eugenol 44.57, 1,8-cineole 14.25, methyl_eugenol 2.2 | **R-F1 통과(어려움 아님)** |
| W4407413901 | CV6 | 1 | 유제놀-리날룰형 | linalool 29.45, eugenol 51.46, 1,8-cineole 15.92, methyl_eugenol 3.17 | **R-F1 통과(어려움 아님)** |
| W4407413901 | CV7 | 1 | 유제놀-리날룰형 | linalool 36.93, eugenol 44.39, 1,8-cineole 17.13, methyl_eugenol 1.55 | **R-F1 통과(어려움 아님)** |
| W4407413901 | CV8 | 1 | 유제놀-리날룰형 | linalool 39.04, eugenol 43.02, 1,8-cineole 15.85, methyl_eugenol 2.08 | **R-F1 통과(어려움 아님)** |
| W4407413901 | CV9 | 1 | 유제놀-리날룰형 | linalool 29.23, eugenol 45.49, 1,8-cineole 15.78, methyl_eugenol 9.49 | **R-F1 통과(어려움 아님)** |
| W4407413901 | Genovese Superbo | 1 | 유제놀형 | linalool 24.58, eugenol 50.09, 1,8-cineole 13.94, methyl_eugenol 11.39 | **R-F1 통과(어려움 아님)** |
| W4407413901 | Superbo (Genovese Superbo) | 1 | 메틸유제놀-유제놀형 | linalool 10.79, eugenol 30.83, 1,8-cineole 13.87, methyl_eugenol 44.51 | **R-F1 통과(어려움 아님)** |

"어려움"인 품종은 품종 변경 후보로 표시한다(단계안 5장). 이 표의 기준 향은 노지·온실 문헌값이며 연구실 시험 시설 값이 아니다. 3차 판정(0차수 실측)에서 다시 판정한다.

## 5. 한계

- 목표(헤드스페이스 방출 향, 절대 함량)와 대부분의 기준 향(수증기 증류 정유, 상대 함량)의 측정 정의가 다르다. 핵심 성분 합 기준 비율로 맞췄지만 같은 척도가 아니다.
- 리구리아 논문의 베르가모텐은 cis 이성질체로 적혀 있어 핵심 성분에서 뺐다.
- 에스트라골은 목표 근거 논문 표 3(주요 성분만)에 없어 핵심 성분에서 뺐다. 주의 성분 경고는 별도로 본다.
- 원문 없음 2편(W2889714869, W3157600179)과 보충 자료에만 수치가 있는 2편은 추출하지 못했다.
