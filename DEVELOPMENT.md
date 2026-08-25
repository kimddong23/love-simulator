# 개발 가이드

## 환경 설정

Python 3.11 이상과 최신 웹 브라우저가 필요합니다.

```bash
git clone https://github.com/NLP-team5/love-simulator.git
cd love-simulator
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pytest
FLASK_DEBUG=1 python backend/app.py
```

개발 서버는 `http://localhost:8000`에서 실행됩니다. 데이터베이스가 비어 있으면 서버 시작 시 `data/`의 시나리오를 한 번만 적재합니다.

## 데이터 관리

`data/*.json`은 시나리오 원본입니다. 각 파일은 고유한 `sceneId`를 사용해야 하며, 모든 `nextSceneId`는 같은 파일의 장면 또는 종료 값 `999`를 가리켜야 합니다. 시드를 실행하기 전 모든 파일을 검증하므로 잘못된 파일이 기존 데이터베이스를 부분적으로 덮어쓰지 않습니다.

```bash
# 비어 있는 데이터베이스에만 적재
python backend/seed.py --if-empty

# 기존 시나리오와 랭킹을 모두 삭제하고 다시 적재
python backend/seed.py
```

새 시나리오를 추가하면 시작 화면의 시나리오 카드도 `frontend/index.html`에 추가해야 합니다.

## 프런트엔드

실행 경로는 `frontend/index.html` → `frontend/simple-app.js`입니다. 게임 상태와 API 요청은 이 단일 컨트롤러가 관리합니다. 선택지는 네이티브 버튼으로 렌더링하며, 숫자키 `1`~`9`와 Enter/Space로 선택하고 Escape로 일시정지할 수 있습니다.

## API 계약

- `GET /api/scenarios`
- `GET /api/<scenario_name>/<scene_id>`
- `GET /api/rankings`
- `POST /api/rankings`

`POST /api/rankings`는 아래 JSON을 받습니다.

```json
{
  "nickname": "플레이어",
  "score": 85,
  "scenario_name": "female-friend",
  "play_time": 300,
  "choices_count": 10
}
```

서버는 `scenario_name`을 검증하고 제목을 직접 결정합니다. 입력 오류는 JSON `400` 응답으로 반환됩니다. 리더보드는 점수 내림차순, 동점이면 먼저 등록한 순서로 정렬됩니다.

## 테스트

```bash
python -m pytest backend/tests -q
```

테스트는 메모리 SQLite 데이터베이스를 사용하며 로컬 게임 데이터에 영향을 주지 않습니다.

## 컨테이너 실행

```bash
cp .env.example .env
docker compose up --build
```

프로덕션에서는 다음을 반드시 설정합니다.

- `FLASK_ENV=production`
- 충분히 긴 무작위 `SECRET_KEY`
- 실제 HTTPS 배포 원점만 담은 `CORS_ALLOWED_ORIGINS`

Compose는 Redis를 요청 제한 저장소로 사용합니다. 배포 환경에서는 컨테이너와 SQLite 볼륨을 정기적으로 백업하세요.
