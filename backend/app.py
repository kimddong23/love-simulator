"""
Love Simulator Backend API

연애 시뮬레이션 게임의 백엔드 서버입니다.
Flask를 사용하여 RESTful API를 제공하며, SQLite 데이터베이스를 사용합니다.

주요 기능:
- 시나리오 및 장면 데이터 관리
- 랭킹 시스템
- CORS 및 Rate Limiting 보안 기능
- 정적 파일 서빙

API 엔드포인트:
- GET /api/scenarios: 모든 시나리오 목록 조회
- GET /api/<scenario>/<scene_id>: 특정 장면 데이터 조회
- GET /api/rankings: 랭킹 목록 조회
- POST /api/rankings: 랭킹 등록

작성자: shinjuyong
라이선스: MIT
"""

import logging
import os
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

from flask import Flask, abort, jsonify, request
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import and_, or_
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import HTTPException

# 로깅 설정
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Flask 앱 초기화
app = Flask(__name__, static_folder="../frontend", static_url_path="")

IS_PRODUCTION = os.environ.get("FLASK_ENV") == "production"
DEFAULT_SECRET_KEY = "dev-secret-key-change-in-production"


def validate_production_secret_key(secret_key):
    if not secret_key or secret_key == DEFAULT_SECRET_KEY or len(secret_key) < 32:
        raise RuntimeError(
            "Production requires a non-development SECRET_KEY of at least 32 characters."
        )


def normalize_production_origin(origin):
    parsed_origin = urlparse(origin)
    try:
        port = parsed_origin.port
    except ValueError as error:
        raise RuntimeError(
            "CORS_ALLOWED_ORIGINS must contain comma-separated HTTPS origins."
        ) from error

    hostname = parsed_origin.hostname
    if (
        parsed_origin.scheme != "https"
        or not hostname
        or not re.fullmatch(r"[A-Za-z0-9.-]+", hostname)
        or parsed_origin.username
        or parsed_origin.password
        or parsed_origin.path
        or parsed_origin.params
        or parsed_origin.query
        or parsed_origin.fragment
    ):
        raise RuntimeError(
            "CORS_ALLOWED_ORIGINS must contain comma-separated HTTPS origins."
        )

    normalized_origin = f"https://{hostname.lower()}"
    if port and port != 443:
        normalized_origin = f"{normalized_origin}:{port}"
    return normalized_origin


if IS_PRODUCTION:
    secret_key = os.environ.get("SECRET_KEY")
    configured_origins = [
        origin.strip()
        for origin in os.environ.get("CORS_ALLOWED_ORIGINS", "").split(",")
        if origin.strip()
    ]
    validate_production_secret_key(secret_key)
    if not configured_origins:
        raise RuntimeError("Production requires CORS_ALLOWED_ORIGINS.")
    allowed_origins = [
        normalize_production_origin(origin) for origin in configured_origins
    ]
else:
    secret_key = os.environ.get("SECRET_KEY", DEFAULT_SECRET_KEY)
    allowed_origins = [r"https?://(localhost|127\.0\.0\.1)(:\d+)?$"]

CORS(app, origins=allowed_origins)

# 데이터베이스 경로를 절대 경로로 명확하게 지정
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
instance_path = os.path.join(BASE_DIR, "instance")
os.makedirs(instance_path, exist_ok=True)
db_path = os.path.join(instance_path, "game.db")

app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL", f"sqlite:///{db_path}"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.json.ensure_ascii = False
app.config["SECRET_KEY"] = secret_key

rate_limit_storage_uri = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")
if IS_PRODUCTION and rate_limit_storage_uri == "memory://":
    raise RuntimeError("Production requires a shared RATELIMIT_STORAGE_URI.")

limiter = Limiter(
    app=app,
    key_func=get_remote_address,
    default_limits=(
        ["1000 per day", "200 per hour"]
        if IS_PRODUCTION
        else ["10000 per day", "1000 per hour"]
    ),
    storage_uri=rate_limit_storage_uri,
)

# 데이터베이스 초기화
db = SQLAlchemy(app)


# ===== 데이터베이스 모델 =====
class Scenario(db.Model):
    """시나리오 테이블 모델

    각 연애 시뮬레이션 시나리오의 기본 정보를 저장합니다.
    여러 개의 Scene을 가질 수 있는 1:N 관계입니다.
    """

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False, index=True)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.String(500))
    difficulty = db.Column(db.Integer, default=2)
    scenes = db.relationship(
        "Scene", backref="scenario", lazy="dynamic", cascade="all, delete-orphan"
    )


class Scene(db.Model):
    """장면 테이블 모델

    각 시나리오의 개별 장면 데이터를 저장합니다.
    AI 대사, 캐릭터 감정, 이미지 정보 등을 포함하며,
    여러 개의 Choice를 가질 수 있습니다.
    """

    id = db.Column(db.Integer, primary_key=True)
    sceneId = db.Column(db.Integer, nullable=False)
    aiLine = db.Column(db.Text, nullable=False)
    character_mood = db.Column(db.String(50))
    characterImage = db.Column(db.String(100))
    scenario_name = db.Column(
        db.String(80), db.ForeignKey("scenario.name"), nullable=False, index=True
    )
    choices = db.relationship(
        "Choice",
        backref="scene",
        lazy="select",
        cascade="all, delete-orphan",
        order_by="Choice.id",
    )
    __table_args__ = (
        db.UniqueConstraint("scenario_name", "sceneId", name="uq_scenario_scene"),
    )

    def to_dict(self):
        return {
            "sceneId": self.sceneId,
            "aiLine": self.aiLine,
            "characterMood": self.character_mood,
            "characterImage": self.characterImage,
            "userCards": [choice.to_dict() for choice in self.choices],
        }


class Choice(db.Model):
    """선택지 테이블 모델

    각 장면에서 플레이어가 선택할 수 있는 옵션들을 저장합니다.
    호감도 변화량과 다음 장면 ID를 포함합니다.
    """

    id = db.Column(db.Integer, primary_key=True)
    text = db.Column(db.Text, nullable=False)
    nextSceneId = db.Column(db.Integer, nullable=False)
    favorability = db.Column(db.Integer, nullable=False)
    scene_id = db.Column(
        db.Integer, db.ForeignKey("scene.id"), nullable=False, index=True
    )

    def to_dict(self):
        return {
            "text": self.text,
            "nextSceneId": self.nextSceneId,
            "favorability": self.favorability,
        }


class Ranking(db.Model):
    """랭킹 테이블 모델

    플레이어들의 게임 결과와 점수를 저장합니다.
    랭킹 시스템과 리더보드 기능을 제공합니다.
    """

    id = db.Column(db.Integer, primary_key=True)
    nickname = db.Column(db.String(80), nullable=False, index=True)
    score = db.Column(db.Integer, nullable=False, index=True)
    scenario_name = db.Column(db.String(80), nullable=False, index=True)
    scenario_title = db.Column(db.String(120), nullable=False, index=True)
    play_time = db.Column(db.Integer)
    choices_count = db.Column(db.Integer)
    timestamp = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )


# ===== API 엔드포인트 =====
@app.route("/api/scenarios")
def get_scenarios():
    """모든 시나리오 목록 조회

    Returns:
        JSON: 시나리오 목록 (name, title, description)
    """
    scenarios = Scenario.query.order_by(Scenario.name.asc()).all()
    return jsonify(
        [
            {"name": s.name, "title": s.title, "description": s.description}
            for s in scenarios
        ]
    )


@app.route("/api/<scenario_name>/<int:scene_id>")
def get_scene(scenario_name, scene_id):
    """특정 장면 데이터 조회

    Args:
        scenario_name (str): 시나리오 이름
        scene_id (int): 장면 ID

    Returns:
        JSON: 장면 데이터 (AI 대사, 선택지 등)

    Raises:
        404: 장면을 찾을 수 없는 경우
    """
    scene_data = (
        Scene.query.filter_by(scenario_name=scenario_name, sceneId=scene_id)
        .options(db.joinedload(Scene.choices))
        .first()
    )
    if not scene_data:
        abort(404, description="장면을 찾을 수 없습니다.")
    return jsonify(scene_data.to_dict())


@app.route("/api/rankings", methods=["GET"])
def get_rankings():
    """랭킹 목록 조회

    점수 내림차순으로 정렬된 랭킹 목록을 반환합니다.
    최대 100개까지 제한됩니다.

    Returns:
        JSON: 랭킹 목록 (nickname, score, scenario_name, scenario_title, rank)
    """
    rankings = (
        Ranking.query.order_by(
            Ranking.score.desc(), Ranking.timestamp.asc(), Ranking.id.asc()
        )
        .limit(100)
        .all()
    )
    return jsonify(
        [
            {
                "nickname": r.nickname,
                "score": r.score,
                "scenario_name": r.scenario_name,
                "scenario_title": r.scenario_title,
                "rank": rank,
            }
            for rank, r in enumerate(rankings, start=1)
        ]
    )


@app.route("/api/rankings", methods=["POST"])
@limiter.limit("50 per minute")
def add_ranking():
    """랭킹 등록

    새로운 랭킹 데이터를 등록합니다.
    Rate Limiting: 분당 50개 요청으로 제한

    Request Body:
        nickname (str): 닉네임 (2-12자)
        score (int): 점수 (0-100)
        scenario_name (str): 시나리오 이름
        play_time (int, optional): 플레이 시간(초)
        choices_count (int, optional): 선택 횟수

    Returns:
        JSON: 등록 성공 메시지와 순위

    Raises:
        400: 유효성 검사 실패
        500: 서버 오류
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400, description="JSON 객체가 필요합니다.")

    required_fields = ("nickname", "score", "scenario_name")
    if any(field not in data for field in required_fields):
        abort(
            400,
            description="필수 데이터(nickname, score, scenario_name)가 누락되었습니다.",
        )

    nickname = data["nickname"]
    if not isinstance(nickname, str):
        abort(400, description="닉네임 형식이 잘못되었습니다.")
    if nickname != nickname.strip():
        abort(400, description="닉네임 앞뒤에 공백을 사용할 수 없습니다.")
    if not 2 <= len(nickname) <= 12:
        abort(400, description="닉네임은 2자에서 12자 사이여야 합니다.")
    if not re.fullmatch(r"[가-힣a-zA-Z0-9_ ]+", nickname):
        abort(
            400,
            description="닉네임에는 한글, 영문, 숫자, 밑줄, 공백만 사용 가능합니다.",
        )

    score = data["score"]
    if isinstance(score, bool) or not isinstance(score, int) or not 0 <= score <= 100:
        abort(400, description="점수는 0과 100 사이의 정수여야 합니다.")

    scenario_name = data["scenario_name"]
    if not isinstance(scenario_name, str):
        abort(400, description="시나리오 형식이 잘못되었습니다.")
    optional_values = {}
    for field in ("play_time", "choices_count"):
        if field in data:
            value = data[field]
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 0 <= value <= 2_147_483_647
            ):
                abort(400, description=f"{field}은 0 이상의 정수여야 합니다.")
            optional_values[field] = value

    try:
        scenario = Scenario.query.filter_by(name=scenario_name).first()
        if not scenario:
            abort(400, description="존재하지 않는 시나리오입니다.")

        new_ranking = Ranking(
            nickname=nickname,
            score=score,
            scenario_name=scenario.name,
            scenario_title=scenario.title,
            play_time=optional_values.get("play_time"),
            choices_count=optional_values.get("choices_count"),
        )
        db.session.add(new_ranking)
        db.session.commit()

        rank_count = (
            Ranking.query.filter(
                or_(
                    Ranking.score > new_ranking.score,
                    and_(
                        Ranking.score == new_ranking.score,
                        or_(
                            Ranking.timestamp < new_ranking.timestamp,
                            and_(
                                Ranking.timestamp == new_ranking.timestamp,
                                Ranking.id < new_ranking.id,
                            ),
                        ),
                    ),
                )
            ).count()
            + 1
        )

        return jsonify({"message": "랭킹이 등록되었습니다!", "rank": rank_count}), 201
    except SQLAlchemyError as e:
        db.session.rollback()
        logger.error(f"Ranking submission error: {e}", exc_info=True)
        abort(500)


# ===== 메인 HTML 및 정적 파일 서빙 =====
@app.errorhandler(404)
def not_found_error(e):
    """404 에러 핸들러

    확장자가 없는 브라우저 경로만 index.html로 처리해 SPA 라우팅을 지원합니다.
    """
    is_api_path = request.path == "/api" or request.path.startswith("/api/")
    resource_name = request.path.rsplit("/", maxsplit=1)[-1]
    is_navigation_request = request.method in {"GET", "HEAD"} and (
        not resource_name or "." not in resource_name
    )
    if not is_api_path and is_navigation_request:
        return app.send_static_file("index.html")
    return (
        jsonify(error="Not Found", message="요청한 API 리소스를 찾을 수 없습니다."),
        404,
    )


@app.errorhandler(Exception)
def handle_error(e):
    if isinstance(e, HTTPException):
        return jsonify(error=e.name, message=e.description), e.code

    logger.error(f"Unexpected error: {str(e)}", exc_info=True)
    return (
        jsonify(
            error="Internal Server Error", message="서버 내부 오류가 발생했습니다."
        ),
        500,
    )


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        import sys

        sys.modules.setdefault("app", sys.modules[__name__])
        from seed import seed_if_empty

        seed_if_empty()
    port = int(os.environ.get("PORT", "8000"))
    debug = not IS_PRODUCTION and os.environ.get("FLASK_DEBUG", "").lower() in {
        "1",
        "true",
        "yes",
    }
    app.run(host="0.0.0.0", port=port, debug=debug)
