# Love Simulator

선택이 관계와 결말을 바꾸는 웹 기반 인터랙티브 시뮬레이션입니다. Flask API와 Vanilla JavaScript 클라이언트로 구성했으며, 세 가지 시나리오와 전역 리더보드를 제공합니다.

## 화면

<p align="center">
  <img src="docs/gifs/homepage-scroll.gif" width="360" alt="Love Simulator 메인 화면을 위에서 아래로 스크롤하는 모습">
</p>

메인 화면 GIF는 좌우 여백을 제거한 `900×1900` 고해상도 캡처로, 세 시나리오 카드를 위에서 아래로 보여줍니다.

## 핵심 기능

- **세 가지 스토리**: 여사친, 남사친, 선생님 시나리오
- **분기형 진행**: 선택에 따른 호감도 변화와 여러 엔딩
- **결과 분석**: 가장 좋았던 선택과 아쉬운 선택 표시
- **리더보드**: 시나리오가 검증된 전역 데모 점수 순위
- **접근성**: 선택지는 네이티브 버튼이며 숫자키 `1`~`9`, Enter/Space, Escape를 지원
- **운영 안전성**: 입력 검증, 요청 제한, 프로덕션 CORS·비밀키 검증, Docker Compose 지원

## 시나리오 플레이

각 GIF는 Chrome에서 시나리오 선택부터 엔딩과 결과 화면까지 실제로 진행한 고해상도 플레이 기록입니다.

### 여사친

<img src="docs/gifs/female-friend.gif" width="420" alt="여사친 시나리오에서 선택 화면부터 대화, 엔딩, 결과 화면까지 진행하는 17초 GIF">

선택 화면 → 대화 선택 → 엔딩 → 결과 화면 순서로 진행합니다.

### 남사친

<img src="docs/gifs/male-friend.gif" width="420" alt="남사친 시나리오에서 선택 화면부터 대화, 엔딩, 결과 화면까지 진행하는 16초 GIF">

선택 화면 → 대화 선택 → 엔딩 → 결과 화면 순서로 진행합니다.

### 선생님

<img src="docs/gifs/teacher.gif" width="420" alt="선생님 시나리오에서 선택 화면부터 대화, 엔딩, 결과 화면까지 진행하는 15초 GIF">

선택 화면 → 대화 선택 → 엔딩 → 결과 화면 순서로 진행합니다.

> 콘텐츠 안내: 선생님 시나리오는 학업과 진로 멘토링을 소재로 하며, 로맨스 또는 성적 관계를 묘사하지 않습니다.

## 빠른 시작

### 요구 사항

- Python 3.11 이상
- 최신 Chromium 계열 또는 Firefox/Safari 브라우저
- Docker Desktop과 Docker Compose 플러그인 (컨테이너 실행 시)

### 로컬 실행

```bash
git clone https://github.com/NLP-team5/love-simulator.git
cd love-simulator
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pytest
FLASK_DEBUG=1 python backend/app.py
```

브라우저에서 `http://localhost:8000`을 엽니다. 데이터베이스가 비어 있으면 시작 시 `data/`의 시나리오를 자동으로 적재합니다.

Windows PowerShell에서는 가상환경을 다음처럼 활성화합니다.

```powershell
.venv\Scripts\Activate.ps1
```

### 게임 흐름

1. 시작 화면에서 시나리오를 선택합니다.
2. 대화마다 원하는 선택지를 고릅니다.
3. 호감도와 대화 흐름이 즉시 반영됩니다.
4. 엔딩에서 결과를 확인하고 닉네임으로 점수를 등록합니다.
5. 리더보드에서 전체 또는 시나리오별 순위를 확인합니다.

## 데이터 관리

시나리오 원본은 `data/*.json`입니다. 각 파일의 `sceneId`는 고유해야 하며, `nextSceneId`는 같은 시나리오의 장면 또는 종료 값 `999`를 가리켜야 합니다. 시드 도구는 모든 파일을 검증한 뒤 한 트랜잭션으로 반영합니다.

```bash
# 데이터베이스가 비어 있을 때만 적재
python backend/seed.py --if-empty

# 기존 시나리오와 리더보드를 모두 삭제한 뒤 다시 적재
python backend/seed.py
```

두 번째 명령은 데이터를 복구할 수 없게 삭제하므로 개발·데모 환경에서만 사용합니다.

## API

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| `GET` | `/api/scenarios` | 시나리오 목록 |
| `GET` | `/api/<scenario_name>/<scene_id>` | 장면과 선택지 |
| `GET` | `/api/rankings` | 전역 리더보드 |
| `POST` | `/api/rankings` | 점수 등록 |

점수 등록 예시:

```json
{
  "nickname": "플레이어",
  "score": 85,
  "scenario_name": "female-friend",
  "play_time": 300,
  "choices_count": 10
}
```

`nickname`은 2자 이상 12자 이하의 한글·영문·숫자·밑줄·공백만 허용합니다. `score`는 0부터 100까지의 정수여야 합니다. 서버는 `scenario_name`을 검증한 뒤 시나리오 제목을 직접 결정합니다.

### 리더보드 공개 범위

리더보드에는 닉네임, 점수, 시나리오 제목이 공개됩니다. 계정이나 이메일은 수집하지 않으며, 개인을 식별할 수 있는 닉네임은 사용하지 마세요. 현재 점수는 데모 용도로 클라이언트가 제출하는 값이므로 경쟁·보상·공식 순위에 사용하면 안 됩니다. 공개 배포 시 운영자는 보관 기간과 삭제 요청 창구를 별도로 제공해야 합니다.

## Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

기본 개발 주소는 `http://localhost:8000`입니다. 외부 포트를 바꾸려면 `.env`의 `HOST_PORT`를 변경하고, `CORS_ALLOWED_ORIGINS`도 실제 브라우저 원점과 일치시킵니다.

프로덕션에서는 다음 설정이 필요합니다.

| 환경 변수 | 설명 |
| --- | --- |
| `FLASK_ENV=production` | 프로덕션 보안 검증 활성화 |
| `SECRET_KEY` | 충분히 긴 무작위 비밀키 |
| `CORS_ALLOWED_ORIGINS` | 쉼표로 구분한 실제 HTTPS 브라우저 원점 |
| `HOST_PORT` | 호스트에 공개할 포트. 컨테이너 내부 포트는 항상 8000 |
| `DATABASE_URL` | 선택 사항. 기본값은 영속 SQLite 볼륨 |
| `WEB_CONCURRENCY` | Gunicorn 워커 수 |

Compose는 SQLite 데이터 볼륨과 Redis 기반 요청 제한 저장소를 함께 실행합니다.

## 검증

```bash
python -m pytest backend/tests -q
```

현재 API·시드·라우팅 검증은 37개 테스트로 구성되어 있습니다. Chrome 기반 점검에서는 세 시나리오의 모든 선택지 82개를 실행하고, 게임 진행·랭킹 등록·콘솔·네트워크 오류를 확인했습니다.

## 구조

```text
backend/             Flask API, 데이터 모델, 시드 도구, 테스트
frontend/            단일 브라우저 애플리케이션과 정적 자산
data/                시나리오 JSON 원본
docs/gifs/           시나리오별 전체 플레이 GIF
```

## 라이선스

MIT License. 자세한 기여 내역은 [AUTHORS.md](./AUTHORS.md)를 참조하세요.
