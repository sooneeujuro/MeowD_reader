<div align="center">

<img src="assets/logo.png" width="150" alt="MeowD reader logo">

# MeowD reader 🐱

**가볍고 빠른 오프라인 마크다운 뷰어** — `.md` 더블클릭하면 브라우저 탭에 예쁘게 렌더.

VS Code / Cursor는 너무 무겁다 싶을 때. 스크립트 한 개 + 작은 런처가 전부.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

</div>

---

## ✨ 특징

- **오프라인** — 로컬에서 Markdown → HTML 변환, 문서를 외부로 보내지 않음 (인터넷을 쓰는 경우는 아래 표)
- 📑 목차(TOC) 사이드바 · 🌓 라이트/다크 토글 · 📋 코드 복사버튼
- ☑️ 체크리스트(`- [ ]`) · 🔢 표 · 🎨 코드 구문 강조 · 🔍 이미지 클릭 확대
- 🧮 **LaTeX 수식** 렌더 (`$...$` · `$$...$$` → MathJax; 네이티브는 오프라인 번들, 유니버설은 인터넷에서 받음) — `$3 … $4` 같은 금액은 수식으로 보지 않음 (달러 안쪽을 한쪽만 띄었거나 닫는 `$` 바로 뒤가 숫자이면 글자 그대로 둠). `\` · `^` · `_` 가 하나도 없는 `$n$` 도 글자 그대로 두며, 그 안에 `<N, m>` 처럼 붙여 쓴 부등호는 태그로 읽혀 사라질 수 있으니 `n < N` 처럼 띄어 쓰기
- 🖨️ 인쇄/PDF 최적화 (`Ctrl/⌘+P`)
- ✎ **편집 버튼** — 읽기는 브라우저, 편집은 외부 편집기로 (인-브라우저 에디터 없음 = 가벼움)
- 🔒 문서에 든 스크립트는 실행하지 않음 — `<script>` · `on…=` 속성 · `<iframe>` 등은 걸러 내고, `<br>` · `<sub>` · `<details>` · 표 · 그림 같은 서식 태그만 남김 (`style` 은 크기 · 글자색 · 배경색 · 정렬만 남김)

**오프라인에서 되는 것, 인터넷이 필요한 것**

| | 네이티브 (②·③) | 유니버설 (①) |
|---|---|---|
| Markdown 렌더 · 목차 · 테마 · 체크리스트 · 표 · 인쇄 | 오프라인 | 오프라인 |
| 수식 | 오프라인 — 함께 들어 있는 MathJax(`vendor/tex-svg.js`)로 렌더. `\boldsymbol` · `\color` · `\cancel` · `\ce` 같은 확장 명령은 번들에 없어 입력한 그대로 보임 | **인터넷 필요** — 수식이 든 문서를 처음 열 때 MathJax 3.2.2를 `cdn.jsdelivr.net`에서 받음 (확장 명령 파일도 필요할 때 같은 곳에서). 못 받으면 수식은 TeX 원문으로 보이고 안내가 뜸 |
| 코드 구문 강조 · 복사버튼 · 이미지 확대 · 각주 · 편집 버튼 | 있음 | 없음 |
| `.md` 옆의 그림 (상대 경로) | 보임 | 안 보임 — 브라우저가 폴더를 알려 주지 않아 파일 이름만 표시 |
| 웹 주소(`https://…`)로 넣은 그림 | 그 주소에서 받아 옴 | 그 주소에서 받아 옴 |

## 🚀 세 가지 사용법

| 방식 | 대상 | 설치 |
|------|------|------|
| **유니버설 (1파일 HTML)** | 폰 · 맥 · PC 무엇이든 | **없음** — 파일 열어 `.md` 고르면 끝 |
| **Windows 네이티브** | Windows | 빌드 스크립트 1번 |
| **macOS 네이티브** | macOS | 셋업 스크립트 1번 *(experimental)* |

---

### ① 유니버설 — 어떤 기기든, 설치 0

[`universal/md-viewer.html`](universal/md-viewer.html) 과 그 옆 `marked.min.js` 를 같은 폴더에 두고,
`md-viewer.html` 을 브라우저로 열기 → **`.md` 파일을 끌어다 놓거나 "파일 열기"**.

> 폰(사파리·크롬)·맥북·윈도우 전부 동일하게 동작. 두 파일만 같이 있으면 오프라인으로도 됩니다 — 수식 표시만 인터넷이 필요하고, 없으면 수식은 TeX 원문으로 보입니다.

### ② Windows 네이티브 — 탐색기 더블클릭 연결

필요: Python 3 + `pip install markdown pygments` (py launcher 포함 권장)

```powershell
# 저장소 폴더에서
.\build.ps1        # md_view.exe / md_edit.exe 컴파일 (csc.exe, Windows 기본 제공)
.\register.ps1     # 탐색기 "연결 프로그램"에 등록 (HKCU, 관리자 불필요)
```
그 뒤 `.md` 우클릭 → 연결 프로그램 → **Markdown 뷰어**. 제거는 `.\unregister.ps1`.

### ③ macOS 네이티브 — `.md` 더블클릭 연결

필요: Python 3 (`brew install python` 등)

```bash
chmod +x mac/setup_mac.command
./mac/setup_mac.command     # markdown/pygments 설치 + .app 생성 + .md 연결
```
Homebrew Python처럼 라이브러리를 바로 설치할 수 없는 경우에는 전용 가상환경 `~/Library/Application Support/MeowD reader/venv` 를 만들어 거기에 설치합니다.

> ⚠️ 이 스크립트는 Windows에서 작성돼 **macOS 실테스트 전**입니다. 막히면 위 **유니버설** 방식을 쓰면 설치 없이 바로 됩니다 — 에러는 이슈로 환영합니다.

> 네이티브(②·③)는 렌더한 HTML 사본을 임시 폴더의 `md-viewer` 아래(Windows는 `%TEMP%\md-viewer`)에 만들어 브라우저로 엽니다. 여럿이 쓰는 컴퓨터에서 다른 사용자가 그 이름을 먼저 쓰고 있으면 `md-viewer-pages-…` 폴더를 따로 만듭니다. 사흘 넘게 다시 열지 않은 사본은 다음 실행 때 자동으로 지워집니다.

---

## ✎ 편집 버튼은 어떻게 동작하나

브라우저는 보안상 프로그램을 직접 못 띄웁니다. 그래서 `mdedit:` **커스텀 URL 프로토콜**을 등록해 두고,
편집 버튼이 `mdedit:<경로>` 링크를 열면 작은 핸들러(Win: `md_edit.exe` / mac: `.app`)가 받아 **외부 편집기**로 그 파일을 엽니다. 뷰어 자체는 끝까지 **읽기 전용**이라 가볍습니다.

- 편집 버튼으로 열리는 것은 실제로 있는 `.md` · `.markdown` 파일뿐입니다. Windows에서는 `C:\…` 처럼 드라이브 문자로 시작하는 경로여야 합니다 (`\\서버\…` 네트워크 경로는 안 됨). 다른 확장자의 파일을 열면 버튼이 꺼져 있습니다.
- Windows 편집기 변경: 설치 폴더의 `editor.txt` 첫 줄(`#` 주석 제외)에 실행파일(`.exe`) 경로. 이 파일이 없으면 메모장으로 엽니다 — 설치 폴더에서 `Copy-Item editor.example.txt editor.txt` 로 [견본](editor.example.txt)을 복사해 고치세요. `%LOCALAPPDATA%` 같은 환경변수를 쓸 수 있고, `.bat` · `.cmd` 는 쓸 수 없습니다. 지정한 편집기를 실행하지 못하면 알림을 띄우고 메모장으로 엽니다. 업데이트는 `editor.txt` 를 바꾸지 않습니다.
- macOS: 기본 텍스트편집기(`open -t`)

> 💡 설치 직후 편집 버튼이 반응 없으면 **브라우저를 완전히 재시작**하세요 — 브라우저가 새 `mdedit:` 프로토콜을 인식하려면 한 번 재시작이 필요합니다. 누르면 뜨는 "열기?" 창은 **허용**. (그래도 안 열리면 버튼이 파일 경로 안내를 띄워줍니다.)

## 🔄 업데이트

이미 설치해 쓰는 중에 패치가 나오면:

- **Windows**: 설치 폴더에서 `.\update.ps1` 실행 → 바뀐 파일만 받아 적용.
  엔진(`md_view.py`) 패치는 **재빌드 없이** `.md` 다시 열면 끝. 런처(`.cs`)·아이콘이 바뀐 경우에만 자동 재빌드. (기본 연결은 안 건드림)
  파일을 하나라도 받지 못하면 아무것도 바꾸지 않고 오류로 끝나니, 그때는 다시 실행하면 됩니다.
  > ⚠️ **예전에 설치했다면 한 번만**: 옛 `update.ps1` 은 자기 자신을 갱신하지 못합니다. 설치 폴더에서 `Invoke-WebRequest https://raw.githubusercontent.com/sooneeujuro/MeowD_reader/main/update.ps1 -OutFile update.ps1 -UseBasicParsing` 으로 새 파일을 직접 받은 뒤 실행하세요. 그다음부터는 스스로 갱신됩니다.
- **유니버설 링크(GitHub Pages)**: **할 일 없음** — 항상 최신이 서빙됩니다. 브라우저만 새로고침.
- **저장소를 직접 clone한 경우**: `git pull`. 고쳐 둔 `editor.txt` 때문에 멈추면, 그 파일의 이름을 잠시 바꿔 두고 `git pull` 한 뒤 `editor.txt` 로 되돌리세요 (한 번만).

## 📁 구성

```
md_view.py        렌더 엔진 (크로스플랫폼: stdlib + markdown + pygments)
icon.ico          앱 아이콘 (MD-cat)
launcher.cs       Windows Open-with 런처 → md_view.py 실행
md_edit.cs        Windows mdedit: 프로토콜 핸들러
build/register/unregister.ps1   Windows 빌드·등록·해제
update.ps1        Windows 업데이트 (바뀐 파일만 받아 적용)
editor.example.txt              편집 버튼이 열 편집기를 적는 editor.txt 의 견본 (Windows)
mac/setup_mac.command           macOS 셋업
universal/md-viewer.html        설치 없는 1파일 뷰어 (+ marked.min.js)
vendor/tex-svg.js               MathJax 번들 — 네이티브의 오프라인 수식 렌더
tests/                          테스트 (pytest · node tests/*_smoke.js)
```

## 라이선스 / 크레딧

- 코드: [MIT](LICENSE)
- 번들 라이브러리: [marked](https://github.com/markedjs/marked) (MIT) · [MathJax](https://www.mathjax.org) (Apache-2.0, [`vendor/`](vendor/README.md)) · [Pygments](https://pygments.org) (BSD) · [Python-Markdown](https://python-markdown.github.io) (BSD)

<div align="center">

<img src="assets/sketch.png" width="56" alt="">

<sub>made with 🐱 · by <a href="https://github.com/sooneeujuro">@sooneeujuro</a></sub>

</div>
