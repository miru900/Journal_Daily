# Journal Daily

주요 화학·물리 저널의 새 논문을 매일 자동으로 모아 한 페이지에서 보는 개인용 저널 다이제스트입니다.

**🔗 https://miru900.github.io/Journal_Daily/**

## 무엇을 하나요

- 매일 아침(한국 시간 06:37경) 17개 저널의 새 논문을 자동으로 수집합니다.
- 관심 키워드가 들어간 논문을 강조하고, 분야와 이론/실험으로 분류합니다.
- 목록 보기와 달력 보기를 제공하고, 달력에는 저널 이슈(권·호) 발행일이 표시됩니다.

## 수집하는 저널

| 묶음 | 저널 |
|---|---|
| ACS | J. Chem. Theory Comput., J. Phys. Chem. Lett., J. Phys. Chem. A, J. Phys. Chem. B, J. Am. Chem. Soc. |
| AIP·APS | J. Chem. Phys., Phys. Rev. Lett., Phys. Rev. A, Phys. Rev. B |
| RSC·Wiley | Chem. Sci., Phys. Chem. Chem. Phys., Angew. Chem. Int. Ed. |
| Nature·Science | Nature, Nature Chemistry, Nature Communications, Science, Science Advances |

## 페이지 기능

- **목록 / 달력** 보기 전환
- 출판사 묶음 탭, 저널별 켜기·끄기, 탭 단위 모두 켜기·끄기
- **분야 필터**: 전자구조, 양자컴퓨터, 양자 동역학, 분자동역학, 머신러닝, 통계역학 이론
- **이론·계산 / 실험·기타** 필터
- 관심 키워드 강조, 관심도순 정렬, 검색
- 달력에서 이슈를 고르면 그 호에 실린 논문만 모아 보기
- 최근 60일치 논문 보관

## 동작 방식

```
GitHub Actions (매일)  →  scripts/build.py  →  docs/index.html  →  GitHub Pages
      │                        │
      │                        ├─ 저널 RSS 피드 읽기
      │                        └─ ACS는 Crossref API로 읽기 (RSS가 GitHub 서버를 차단)
      └─ 결과를 docs/에 커밋
```

## 폴더 구조

| 경로 | 내용 |
|---|---|
| `config/journals.yml` | 수집할 저널 목록 (RSS 주소 또는 Crossref ISSN) |
| `config/keywords.yml` | 강조할 관심 키워드 |
| `config/fields.yml` | 분야 분류와 이론/실험 구분 기준 단어 |
| `scripts/build.py` | 피드 수집, 분류, 페이지 생성 |
| `scripts/template.html` | 페이지 디자인 |
| `docs/` | 자동 생성되는 페이지와 데이터 (직접 수정하지 않음) |
| `.github/workflows/update.yml` | 매일 실행 일정 |

## 설정 바꾸기

저널이나 키워드를 바꾸려면 `config/` 안의 yml 파일을 고쳐 커밋하면 다음 업데이트부터 반영됩니다. 바로 반영하려면 Actions 탭에서 **Update journal digest → Run workflow**를 실행합니다.

피드를 가져오지 못한 저널은 페이지 맨 아래에 빨간색으로 표시됩니다.

## 내 컴퓨터에서 실행

```bash
pip install -r requirements.txt
python scripts/build.py
```

생성된 `docs/index.html`을 브라우저로 열면 됩니다.
