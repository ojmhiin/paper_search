"""IF>15 저널 화이트리스트 시드 (Concept.md §2 전략).

주의: ISSN/IF 값은 예시이며, 실제 운영 전 최신 JCR/발행처 정보로 검증하세요.
(ESSL = 에너지저장/배터리/소재/전기화학 분야 기준으로 구성. IF 수치는 모델 지식
기반 참고용 추정치이고, Clarivate JCR 원본 조회 결과가 아닙니다.)
ISSN이 틀려도 harvest 단계에서 해당 저널만 "source 해석 실패"로 건너뛰고
전체 수집은 계속 진행되므로 안전합니다. openalex_id는 비워두면 harvest 시
ISSN으로 자동 해석되어 채워집니다.
"""
from sqlalchemy.orm import Session
from .models import Journal

# (name, 대표 ISSN, IF(추정·검증 필요), field)
SEED = [
    # ── 멀티/일반 톱저널 ──
    ("Nature",                                    "1476-4687", 50.5, "multidisciplinary"),
    ("Nature Materials",                          "1476-1122", 41.0, "materials"),
    ("Nature Nanotechnology",                     "1748-3395", 38.0, "materials"),
    ("Nature Chemistry",                          "1755-4349", 21.0, "chemistry"),
    ("Nature Catalysis",                          "2520-1158", 40.0, "chemistry"),
    ("National Science Review",                   "2053-714X", 20.0, "multidisciplinary"),

    # ── 에너지 / 배터리 ──
    ("Nature Energy",                             "2058-7546", 56.7, "energy"),
    ("Joule",                                     "2542-4351", 38.6, "energy"),
    ("Energy & Environmental Science",            "1754-5706", 32.4, "energy"),
    ("Advanced Energy Materials",                 "1614-6840", 24.4, "energy"),
    ("Energy Storage Materials",                  "2405-8297", 20.4, "energy"),
    ("ACS Energy Letters",                        "2380-8195", 22.0, "energy"),
    ("InfoMat",                                   "2567-3165", 27.0, "energy"),

    # ── 소재 ──
    ("Advanced Materials",                         "1521-4095", 27.4, "materials"),
    ("Advanced Functional Materials",              "1616-3028", 19.0, "materials"),
    ("Matter",                                     "2590-2385", 17.0, "materials"),
    ("Progress in Materials Science",              "0079-6425", 37.0, "materials"),
    ("Materials Today",                            "1369-7021", 21.0, "materials"),

    # ── 화학 / 전기화학 ──
    ("Journal of the American Chemical Society",  "1520-5126", 15.0, "chemistry"),
    ("Angewandte Chemie Int. Ed.",                 "1521-3773", 16.1, "chemistry"),
    ("Chem",                                       "2451-9308", 19.0, "chemistry"),
    ("Chemical Society Reviews",                   "1460-4744", 46.0, "chemistry"),
    ("Chemical Reviews",                           "1520-6890", 62.0, "chemistry"),
    ("Accounts of Chemical Research",              "1520-4898", 18.0, "chemistry"),
    ("ACS Nano",                                   "1936-086X", 16.0, "chemistry"),
]


def seed_journals(session: Session) -> None:
    existing = {j.issn for j in session.query(Journal).all()}
    added = 0
    for name, issn, impact, field in SEED:
        if issn in existing:
            continue
        session.add(Journal(name=name, issn=issn, impact_factor=impact, field=field, is_active=True))
        added += 1
    if added:
        session.commit()
        print(f"[seed] {added}개 저널 추가 완료")
    else:
        print("[seed] 이미 시드됨 (건너뜀)")
