"""LLM 계약 시험(간결화 계획 4.1-4, SP-01b).

작업마다 시스템 프롬프트·프롬프트 해시·프롬프트 버전·출력 스키마(와 그 클래스 이름)가 기준 제품 코드(58d9997)와
같은지 본다. 프롬프트와 JSON 스키마는 provenance(`prompt_hash`, `prompt_version`, `schema_name`)와 실제 API 요청에
들어가므로, 같으면 그 조각은 실제 API 재검증(REAL_TESTED)이 필요 없다(계획 4.3). 다르면 의도한 변화인지 확인하고
실제 API로 다시 검증한 뒤에만 이 표를 고친다. 스키마 해시는 `model_json_schema()`를 키 정렬·공백 없는 JSON으로 만든
sha256이라 pydantic 버전에 따라 달라질 수 있어, 버전이 기준과 다르면 그 부분만 이유를 밝혀 건너뛴다.

JSON 스키마에 나오지 않는 검증 설정(엄격 모드 `Field(strict=True)`, `ConfigDict(allow_inf_nan=False)`, `extra` 등)은
스키마 해시가 보지 못한다(SP-01b 검증 지적). 이것은 실제 API 요청이 아니라 응답을 받는 쪽의 검사라 실제 API 재검증
기준에는 넣지 않고, 따로 **검증 설정 해시**(출력 스키마에서 필드 주석으로 닿는 모델마다 `model_config`와 필드 정의
`repr(FieldInfo)`. 필드 주석 안의 `Annotated` 설정까지 담는다)로 본다. 모의 시험 가운데
`tests/test_stage_d_review_fixes_b.py`의 F08(수치 필드 엄격 모드)·F11(모의 응답 스키마 위반은 LLM 실패)도 이 설정을
지킨다. 검증 설정 해시도 pydantic 버전이 기준과 다르면 건너뛴다(`FieldInfo`의 repr 모양이 버전에 따라 다를 수 있다)."""
import hashlib
import json
import typing

import pydantic
import pytest

from herb_ai.llm.prompts import PROMPT_VERSION, SYSTEM_PROMPTS, prompt_hash
from herb_ai.llm.schemas import SCHEMAS

BASE_PYDANTIC = ("2.13.5", "2.46.5")      # 스키마 해시를 만든 pydantic, pydantic_core 버전
# 작업 → (SYSTEM_PROMPTS[작업]의 sha256, prompt_hash(작업), SCHEMAS[작업].__name__, 스키마 정규 JSON의 sha256)
EXPECTED = {
    "screen": ("53b8523c0bff4a281b63b255eef655d1833a5761b4aae5a31828bece6b6117e2", "sha256:53b8523c0bff4a28",
               "ScreeningDraft", "5d6c615d5335f3c784eef47c01dbd15baeee0f801e7b779a476186b5a75fbb70"),
    "extract": ("02097a83ae04b172eed41042efd45b0917a6c7e786b5abc422f8b3f6ae28d9e7", "sha256:02097a83ae04b172",
                "ExtractionDraft", "2120d726ff8e688e313bc0b5a3a6a214f3f0eb9fc6e34eb5dd6888b87be27881"),
    "draft_interpretation": ("cd441b5f7bff0e04f45c2c7395cf403daf261c845ad3ce6d3a423cf7c8ed9eae",
                             "sha256:cd441b5f7bff0e04", "InterpretationDraft",
                             "5838edd496ac4fa721c8ba0bc9dc4f08fee906fcf882d14799b485d2d1a33843"),
    "propose_factors": ("8859324087391d18ebc180e7fb3c1c01431d2a37e0909c9999be20d752d0058b", "sha256:8859324087391d18",
                        "FactorProposalDraft", "d66698952b9b8b00a0c6442c0ec3b4602652a65e03e635a0b6f6e1c72ebf205b"),
    "propose_modification": ("8b18e0c3ba2479236a1df2559981d8b88475b294ea7f2db999bd9254715a2304",
                             "sha256:8b18e0c3ba247923", "Agent2Draft",
                             "dbda49cd00d7012665ecc999b9a905c682d5969fb1ee710719116aca4481c1ed"),
    "draft_judgment": ("ff3e8cef25c522a17359698dbb9b558c3cf70cc31c3fb79c6d22af0848652619", "sha256:ff3e8cef25c522a1",
                       "JudgmentDraft", "9461f4cde11013d9832263b6c8a8508e2a16732348a2992e749545f447d43b6f"),
    "propose_round_modification": ("7f1b836603fcec5e5a983416509bd5f7df9d6b282b835bd839a85171216124fc",
                                   "sha256:7f1b836603fcec5e", "RoundAgent2Draft",
                                   "dd2d3044e04b4d6158d104145224c50ea174c9369e34fc0279f6b4433cde4e51"),
    "draft_round_judgment": ("038ff0aa0b8da698a3c4154ac77a65b11ac8c4cb793e006e55a3060f22e22caf",
                             "sha256:038ff0aa0b8da698", "RoundJudgmentDraft",
                             "01a025a36f626e943617e96d2f6ba1c282635aab35d37b9f172ab180ac8c05dd"),
}


# 작업 → 검증 설정 해시(아래 `_validation_settings`의 sha256)
EXPECTED_SETTINGS = {
    "screen": "c5245aeb033030e793c76ce6374a87ff0d81ab28c9cf6885fc74d0164faf473f",
    "extract": "f00ca510c565f4b532817172b2a213a6ae9588c40aacf9a4900424ea3d03767a",
    "draft_interpretation": "d1bf906450b5e5e28a86a0e463bc2ccd90acf34d80cde1d0011fc1da01070de6",
    "propose_factors": "8a2185feb9790d8bc7d7549c336556fb5871ee9dcf36c713d3a25a1bfd73fd1b",
    "propose_modification": "e710433dbc146a15a31e6615b1ede5113f27d68fdaa65f655af1e3511b913b64",
    "draft_judgment": "6cb47ea5ca7b1b8c73dc5b97f0f9e564d2344078645c909bb7472f64f3f0790f",
    "propose_round_modification": "488c6eedfe9857acb75c0777052590df6dab4aef1d837b5d9d6f69d8af8365e1",
    "draft_round_judgment": "67e1575a1e97fceb65eba1b0783c1c1329a22190d8df9eee86ac6e6a685d747d",
}


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_prompt_contracts():
    assert PROMPT_VERSION == "stage-a-1.1"
    assert list(SYSTEM_PROMPTS) == list(SCHEMAS) == list(EXPECTED)      # 작업 이름과 순서
    got = {t: (_sha(SYSTEM_PROMPTS[t]), prompt_hash(t), SCHEMAS[t].__name__) for t in SYSTEM_PROMPTS}
    assert got == {t: v[:3] for t, v in EXPECTED.items()}


def test_schema_contracts():
    if (pydantic.version.VERSION, pydantic.version.__pydantic_core_version__) != BASE_PYDANTIC:
        pytest.skip(f"pydantic 버전이 스키마 해시 기준({BASE_PYDANTIC})과 달라 비교하지 않는다")
    got = {t: _sha(json.dumps(SCHEMAS[t].model_json_schema(), sort_keys=True, ensure_ascii=False,
                              separators=(",", ":"))) for t in SCHEMAS}
    assert got == {t: v[3] for t, v in EXPECTED.items()}


def _models_in(ann) -> list[type]:
    out = [ann] if isinstance(ann, type) and issubclass(ann, pydantic.BaseModel) else []
    for a in typing.get_args(ann):
        out += _models_in(a)
    return out


def _validation_settings(model: type[pydantic.BaseModel]) -> str:
    """모델과 필드 주석으로 닿는 모델마다 `model_config`(키 정렬)와 필드 정의의 repr(필드 순서). 모델 이름순."""
    blocks, todo = {}, [model]
    while todo:
        cls = todo.pop()
        if cls.__name__ in blocks:
            continue
        lines = [f"{cls.__name__} {sorted(cls.model_config.items())!r}"]
        for name, field in cls.model_fields.items():
            lines.append(f" {name} {field!r}")
            todo += _models_in(field.annotation)
        blocks[cls.__name__] = "\n".join(lines)
    return "\n".join(blocks[k] for k in sorted(blocks))


def test_validation_settings_contracts():
    if (pydantic.version.VERSION, pydantic.version.__pydantic_core_version__) != BASE_PYDANTIC:
        pytest.skip(f"pydantic 버전이 검증 설정 해시 기준({BASE_PYDANTIC})과 달라 비교하지 않는다")
    got = {t: _sha(_validation_settings(SCHEMAS[t])) for t in SCHEMAS}
    assert got == EXPECTED_SETTINGS
