사계절한식뷔페 - 안드로이드 앱 (Kivy)

[APK 만드는 가장 쉬운 방법: GitHub Actions]
1) github.com 에 로그인 → New repository (비공개 Private 권장) 생성
2) 이 폴더 안의 모든 파일(.github 폴더 포함)을 저장소에 업로드
3) 저장소 상단 Actions 탭 → "Build APK" → Run workflow
4) 20~40분 뒤 완료되면 Artifacts 의 sagyejeol-buffet-apk 다운로드 (zip 안에 .apk)
5) 폰으로 apk 옮겨 설치 (설정에서 "출처를 알 수 없는 앱 설치" 허용)

[PC에서 직접 만들기]
Windows는 WSL2(Ubuntu)에서:  pip install buildozer  →  buildozer android debug
