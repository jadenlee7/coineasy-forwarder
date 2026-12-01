<p align="center">
  <img src="docs/brand/coineasy-logo-oct.svg" alt="CoinEasy" width="280">
</p>

# CoinEasy Channel Forwarder · 코인이지 채널 포워더

**한국어** · **English**

클라이언트 공지를 @coiniseasy로 포워드하는 봇입니다. 소스 채널은 이 README에 적힌 대로 Wallet V KR, Squid KR, Yellow KR, OriginTrail KR, Babylon, 마당입니다.

Forwards client announcements to @coiniseasy. Source channels listed in this README: Wallet V KR, Squid KR, Yellow KR, OriginTrail KR, Babylon, and Madang.

[웹사이트](https://www.coineasy.xyz/) · [인사이트](https://insights.coineasy.xyz/) · [배우기](https://learn.coineasy.xyz/) · [X](https://x.com/Coiniseasy) · [텔레그램](https://t.me/coiniseasy) · [YouTube](https://www.youtube.com/@CoinEasy)

---

# CoinEasy Channel Forwarder Bot

Wallet V KR / Squid KR / Yellow KR / OriginTrail KR / Babylon / Madang 채널의 새 공지를 **@coiniseasy** 로 자동 포워딩합니다.

## 작동 방식
- Telethon **user account** 사용 (봇 admin 권한 불필요)
- 원본 그대로 forward → 출처 자동 표시
- Madang 전달 오류는 결과 확인이 필요하므로 복사 게시로 재시도하지 않습니다.
- StringSession 방식 → Railway에 세션 파일 업로드 불필요

## 사전 준비
사용할 텔레그램 계정이 다음 채널에 모두 가입되어 있어야 함:
- @WalletvKR (소스)
- @squid_kor_update (소스)
- @YellowKorea_ann (소스)
- @Origintrailkr (소스)
- @babylonBTC (소스)
- @madangfunann (소스 — 새 공지만 처리, 기존 공지 소급 전달 없음)
- @coiniseasy (목적지 — **포스팅 권한 필요, 즉 admin이거나 본인 소유**)

## 1단계: 로컬에서 세션 문자열 생성 (1회만)

```bash
pip install -r requirements.txt
export TELEGRAM_API_ID=12345         # my.telegram.org
export TELEGRAM_API_HASH=abcdef...
python generate_session.py
```

전화번호 + OTP 입력하면 긴 문자열이 출력됨. 복사해두세요.

## 2단계: Railway 배포

새 Railway 서비스 생성 후 환경변수 3개 설정:

| 이름 | 값 |
|---|---|
| `TELEGRAM_API_ID` | 12345 |
| `TELEGRAM_API_HASH` | abcdef... |
| `TELETHON_SESSION_STRING` | (1단계에서 복사한 문자열) |

선택:
| 이름 | 기본값 |
|---|---|
| `COINEASY_ANNOUNCE_CHANNEL` | `coiniseasy` |

배포 후 로그에서 다음 메시지 확인:
```
✓ source @WalletvKR -> ...
✓ source @squid_kor_update -> ...
✓ source @YellowKorea_ann -> ...
✓ source @Origintrailkr -> ...
✓ source @babylonBTC -> ...
✓ source @madangfunann -> ...
✓ destination -> ...
Listening for new messages...
```

## 소스 채널 추가
`forwarder.py` 의 `SOURCE_CHANNELS` 리스트에 추가 → redeploy.

## 로컬 검증
`python3 -B -m unittest discover -s tests -v`는 Telethon을 가져오거나 세션에
접속하지 않고 전달 함수와 소스 목록을 검증합니다.

## 보안 주의
`TELETHON_SESSION_STRING` 은 본인 텔레그램 계정 로그인 권한과 동일합니다.
절대 git에 커밋하지 말고, Railway secret으로만 관리하세요.
