# Journal digest

관심 저널의 새 논문을 매일 모아서 한 페이지로 보여 주는 개인 홈페이지예요. GitHub Actions가 매일 아침 저널 RSS를 읽어 페이지를 다시 만들고, GitHub Pages가 그 페이지를 보여 줘요.

## 처음 설정 (한 번만)

1. **저장소 만들기**: GitHub에서 New repository. 이름은 자유예요. `사용자명.github.io`로 하면 주소가 `https://사용자명.github.io`가 되고, 다른 이름이면 `https://사용자명.github.io/저장소이름`이 돼요. Public으로 만드세요.
2. **파일 올리기**: 이 폴더의 내용을 전부 올려요. `.github` 폴더(숨김 폴더)도 꼭 같이 올라가야 해요. 웹에서 올릴 때는 "uploading an existing file"에 폴더째 끌어다 놓으면 돼요.
3. **쓰기 권한 확인**: Settings → Actions → General → Workflow permissions에서 "Read and write permissions"를 선택하고 Save.
4. **첫 실행**: Actions 탭 → "Update journal digest" → Run workflow. 1~2분이면 끝나요.
5. **페이지 켜기**: Settings → Pages → Source를 "Deploy from a branch", Branch를 `main` / `/docs`로 두고 Save.
6. 1~2분 뒤 위 주소로 접속하면 페이지가 떠요.

그다음부터는 매일 한국 시간 오전 6시 37분쯤 자동으로 업데이트돼요.

## 고치는 법

| 바꾸고 싶은 것 | 파일 |
|---|---|
| 저널 추가·삭제 | `config/journals.yml` |
| 관심 키워드 | `config/keywords.yml` |
| 분야 분류, 이론·실험 구분 기준 단어 | `config/fields.yml` |
| 업데이트 시각 | `.github/workflows/update.yml`의 `cron` (UTC 기준, `37 21 * * *` = 한국 시간 06:37) |
| 페이지 모양 | `scripts/template.html` |

파일을 고치고 커밋하면 다음 업데이트부터 반영돼요. 바로 보고 싶으면 Actions에서 Run workflow를 누르세요.

## 페이지 기능

- **목록 / 달력** 보기 전환. 달력은 출판일 기준으로 날짜마다 논문 수와 관심 논문 수를 보여 주고, 날짜를 누르면 그날 논문이 아래에 떠요.
- 달력의 초록색 **"JCTC 22(23)"** 표시는 그날 나온 이슈(권·호)예요. 날짜를 누르고 아래 이슈 버튼을 누르면 그 호에 실린 논문만 모아 볼 수 있어요. 권·호 정보는 Crossref(ACS)와 RSS에 권·호가 들어 있는 저널(Science, Angew. 등)에서만 나와요.
- 초록 자리에 서지 정보만 있는 경우(Science, Angew. EarlyView)는 초록을 비우고, APS의 저자 목록이나 Nature의 "Published online" 머리말은 잘라내요.
- 출판사 묶음 탭과 저널별 켜기/끄기, 지금 탭의 저널을 한 번에 켜고 끄는 "모두 켜기 / 모두 끄기"
- **분야** 버튼(전자구조, 양자컴퓨터, 양자 동역학, 분자동역학, 머신러닝, 통계역학 이론): 여러 개를 누르면 그중 하나라도 해당하는 논문이 보여요.
- **이론·계산만 / 실험·기타만** 필터. 제목과 초록의 단어로 자동 분류해요. Nature·Science 계열은 RSS 초록이 한두 문장이라 분류가 잘 안 되는 편이고, 이론 신호가 없으면 "실험·기타"로 들어가요. Nature의 뉴스·논평 기사는 "뉴스·논평"으로 따로 표시돼요.
- 관심 키워드가 들어간 논문은 왼쪽에 주황색 줄과 키워드 표시, 제목과 초록에서 강조
- "관심 논문만", "관심도순" 정렬, 검색
- 기간 필터와 달력은 **출판일** 기준이에요. NEW 표시는 페이지에 처음 들어온 지 36시간 안의 논문이에요.
- 논문은 최근 60일치를 보관해요.
- 필터 설정은 브라우저에 기억돼요.

## 문제가 생기면

- **피드를 못 가져올 때**: 페이지 맨 아래에 "가져오지 못한 피드"가 빨간색으로 나와요. 저널 홈페이지의 RSS 아이콘에서 주소를 다시 확인해 `config/journals.yml`을 고치세요. 특히 AIP(J. Chem. Phys.)는 사이트 개편 때 주소가 바뀌는 일이 잦아요.
- **HTTP 403**: 일부 출판사는 GitHub 서버에서 오는 RSS 요청을 막아요. ACS가 그래서 `url` 대신 `crossref: <ISSN>`으로 받아오게 해 뒀어요. 다른 저널도 403이 나면 같은 방식으로 바꾸면 돼요. Crossref 결과에는 초록이 없는 논문도 있어요.
- **자동 업데이트가 멈췄을 때**: GitHub은 60일 동안 활동이 없는 저장소의 예약 실행을 멈춰요. 매일 업데이트 커밋이 생기니 보통은 문제없지만, 멈췄다면 Actions 탭에서 다시 켜면 돼요.

## 내 컴퓨터에서 돌려 보기

```
pip install -r requirements.txt
python scripts/build.py
```

`docs/index.html`을 브라우저로 열면 돼요.
