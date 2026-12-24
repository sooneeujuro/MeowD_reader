# vendor

여기 있는 파일은 MeowD reader가 만든 것이 아니라, 함께 배포하는 다른 프로젝트의 번들입니다.

| 파일 | 출처 | 라이선스 |
|------|------|----------|
| `tex-svg.js` | [MathJax](https://www.mathjax.org) 3.2.2 (MathJax Consortium) — npm 패키지 `mathjax@3.2.2` 의 `es5/tex-svg.js`, 수정 없음 | Apache License 2.0 — 전문은 [`LICENSE-MathJax.txt`](LICENSE-MathJax.txt) |

`tex-svg.js` 의 SHA-256: `d4295dc33744836935c1399feece5159577b34c5c8ffb9f1c6324cd82e03a882`

이 파일을 다른 판으로 바꿀 때는 위 표와 SHA-256, 그리고 `universal/md-viewer.html` 의 `MATHJAX_URL` · `MATHJAX_INTEGRITY` (유니버설 뷰어가 같은 파일을 CDN에서 받을 때 쓰는 주소와 무결성 값)도 함께 바꿔야 합니다. 어긋나면 `tests/` 가 알려 줍니다.
