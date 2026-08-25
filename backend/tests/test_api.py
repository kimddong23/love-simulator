"""
API endpoint tests for Love Simulator
"""

import json
from datetime import datetime, timedelta, timezone

import pytest
from app import (
    DEFAULT_SECRET_KEY,
    Ranking,
    Scenario,
    Scene,
    db,
    normalize_production_origin,
    validate_production_secret_key,
)
from seed import seed_data, seed_if_empty
from sqlalchemy.exc import IntegrityError


class TestScenarioEndpoints:
    """Test scenario API endpoints"""

    def test_get_scenarios(self, client):
        """Test GET /api/scenarios endpoint"""
        response = client.get("/api/scenarios")
        assert response.status_code == 200
        data = json.loads(response.data)
        assert isinstance(data, list)
        assert len(data) == 3

        # Verify scenario structure
        for scenario in data:
            assert "name" in scenario
            assert "title" in scenario
            assert "description" in scenario

    def test_get_female_friend_scenario(self, client):
        """Test female friend scenario endpoint"""
        response = client.get("/api/female-friend/1")
        assert response.status_code == 200
        data = json.loads(response.data)
        assert "sceneId" in data
        assert "aiLine" in data
        assert "userCards" in data
        assert len(data["userCards"]) == 3
        assert [card["text"] for card in data["userCards"]] == [
            "Choice 1",
            "Choice 2",
            "Choice 3",
        ]

    def test_get_male_friend_scenario(self, client):
        """Test male friend scenario endpoint"""
        response = client.get("/api/male-friend/1")
        assert response.status_code == 200
        data = json.loads(response.data)
        assert "sceneId" in data
        assert "aiLine" in data
        assert "userCards" in data

    def test_get_teacher_scenario(self, client):
        """Test teacher scenario endpoint"""
        response = client.get("/api/teacher/1")
        assert response.status_code == 200
        data = json.loads(response.data)
        assert "sceneId" in data
        assert "aiLine" in data
        assert "userCards" in data

    def test_invalid_scene_number(self, client):
        """Test invalid scene number"""
        response = client.get("/api/female-friend/999")
        assert response.status_code == 404


class TestConfigurationValidation:
    @pytest.mark.parametrize("secret_key", [None, "", DEFAULT_SECRET_KEY, "a" * 31])
    def test_rejects_missing_default_or_short_production_secret_key(self, secret_key):
        with pytest.raises(RuntimeError, match="at least 32 characters"):
            validate_production_secret_key(secret_key)

    def test_accepts_valid_production_secret_key(self):
        validate_production_secret_key("a" * 32)

    @pytest.mark.parametrize(
        ("origin", "normalized"),
        [
            ("https://Example.COM", "https://example.com"),
            ("https://example.com:8443", "https://example.com:8443"),
            ("https://example.com:443", "https://example.com"),
        ],
    )
    def test_normalizes_literal_production_origins(self, origin, normalized):
        assert normalize_production_origin(origin) == normalized

    @pytest.mark.parametrize(
        "origin",
        [
            "https://.*",
            "https://example.com/",
            "http://example.com",
            "https://user@example.com",
            "https://example.com/path",
        ],
    )
    def test_rejects_non_literal_production_origins(self, origin):
        with pytest.raises(RuntimeError, match="HTTPS origins"):
            normalize_production_origin(origin)


class TestRankingEndpoints:
    """Test ranking API endpoints"""

    def test_get_rankings_empty(self, client):
        """Test GET /api/rankings with empty database"""
        response = client.get("/api/rankings")
        assert response.status_code == 200
        data = json.loads(response.data)
        assert isinstance(data, list)

    def test_post_ranking(self, client):
        """Test POST /api/rankings"""
        ranking_data = {
            "scenario_name": "female-friend",
            "nickname": "테스트",
            "score": 85,
            "play_time": 120,
            "choices_count": 7,
        }
        response = client.post(
            "/api/rankings",
            data=json.dumps(ranking_data),
            content_type="application/json",
        )
        assert response.status_code == 201
        data = json.loads(response.data)
        assert "message" in data
        assert data["rank"] == 1

        ranking = Ranking.query.one()
        assert ranking.scenario_name == "female-friend"
        assert ranking.scenario_title == "친구에서 연인으로 (여사친)"
        assert ranking.play_time == 120
        assert ranking.choices_count == 7
        assert not hasattr(ranking, "ip_address")

    @pytest.mark.parametrize("nickname", [" Tester", "Tester ", " Tester "])
    def test_post_ranking_rejects_boundary_whitespace(self, client, nickname):
        response = client.post(
            "/api/rankings",
            json={
                "scenario_name": "female-friend",
                "nickname": nickname,
                "score": 85,
            },
        )
        assert response.status_code == 400
        assert Ranking.query.count() == 0

    @pytest.mark.parametrize("nickname", ["Test User", "ABCDEFGHIJKL"])
    def test_post_ranking_accepts_valid_nickname_boundaries(self, client, nickname):
        response = client.post(
            "/api/rankings",
            json={
                "scenario_name": "female-friend",
                "nickname": nickname,
                "score": 85,
            },
        )
        assert response.status_code == 201
        assert Ranking.query.one().nickname == nickname

    def test_post_ranking_invalid_data(self, client):
        """Test POST /api/rankings with missing data"""
        ranking_data = {
            "nickname": "테스트",
            "score": 85,
            # scenario_name missing
        }
        response = client.post(
            "/api/rankings",
            data=json.dumps(ranking_data),
            content_type="application/json",
        )
        assert response.status_code == 400
        assert response.get_json() == {
            "error": "Bad Request",
            "message": "필수 데이터(nickname, score, scenario_name)가 누락되었습니다.",
        }

    @pytest.mark.parametrize(
        "payload",
        [
            [],
            {"scenario_name": "female-friend", "nickname": "A", "score": 10},
            {
                "scenario_name": "female-friend",
                "nickname": "nickname-too-long",
                "score": 10,
            },
            {"scenario_name": "female-friend", "nickname": "bad!", "score": 10},
            {"scenario_name": "female-friend", "nickname": "Tester", "score": "10"},
            {"scenario_name": "missing", "nickname": "Tester", "score": 10},
            {
                "scenario_name": "female-friend",
                "nickname": "Tester",
                "score": 10,
                "play_time": -1,
            },
            {
                "scenario_name": "female-friend",
                "nickname": "Tester",
                "score": 10,
                "choices_count": True,
            },
        ],
    )
    def test_post_ranking_rejects_invalid_payload(self, client, payload):
        response = client.post("/api/rankings", json=payload)
        assert response.status_code == 400
        assert response.is_json
        assert Ranking.query.count() == 0

    def test_ranking_order_and_global_rank(self, client, app):
        oldest = datetime(2024, 1, 1, tzinfo=timezone.utc)
        with app.app_context():
            db.session.add_all(
                [
                    Ranking(
                        nickname="Oldest",
                        score=90,
                        scenario_name="teacher",
                        scenario_title="spoofed",
                        timestamp=oldest,
                    ),
                    Ranking(
                        nickname="Middle",
                        score=90,
                        scenario_name="male-friend",
                        scenario_title="spoofed",
                        timestamp=oldest + timedelta(seconds=1),
                    ),
                    Ranking(
                        nickname="Lower",
                        score=80,
                        scenario_name="female-friend",
                        scenario_title="spoofed",
                        timestamp=oldest,
                    ),
                ]
            )
            db.session.commit()

        response = client.get("/api/rankings")
        assert response.get_json() == [
            {
                "nickname": "Oldest",
                "score": 90,
                "scenario_name": "teacher",
                "scenario_title": "spoofed",
                "rank": 1,
            },
            {
                "nickname": "Middle",
                "score": 90,
                "scenario_name": "male-friend",
                "scenario_title": "spoofed",
                "rank": 2,
            },
            {
                "nickname": "Lower",
                "score": 80,
                "scenario_name": "female-friend",
                "scenario_title": "spoofed",
                "rank": 3,
            },
        ]

        response = client.post(
            "/api/rankings",
            json={"scenario_name": "female-friend", "nickname": "Newest", "score": 90},
        )
        assert response.status_code == 201
        assert response.get_json()["rank"] == 3


class TestSeedData:
    def _write_scenario(self, data_dir, scene_id=1, next_scene_id=999):
        (data_dir / "sample.json").write_text(
            json.dumps(
                {
                    "scenarioTitle": "Sample",
                    "scenes": [
                        {
                            "sceneId": scene_id,
                            "aiLine": "Hello",
                            "userCards": [
                                {
                                    "text": "Continue",
                                    "nextSceneId": next_scene_id,
                                    "favorability": 1,
                                }
                            ],
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

    def test_seed_if_empty_is_non_destructive(self, app, tmp_path):
        self._write_scenario(tmp_path)
        with app.app_context():
            assert seed_if_empty(str(tmp_path)) is False
            assert Scenario.query.count() == 3

    def test_nonempty_rankings_prevent_non_reset_seeding(self, app, tmp_path):
        self._write_scenario(tmp_path)
        with app.app_context():
            for scenario in Scenario.query.all():
                db.session.delete(scenario)
            ranking = Ranking(
                nickname="Tester",
                score=85,
                scenario_name="female-friend",
                scenario_title="친구에서 연인으로 (여사친)",
            )
            db.session.add(ranking)
            db.session.commit()

            assert Scenario.query.count() == 0
            assert seed_if_empty(str(tmp_path)) is False
            assert seed_data(reset=False, data_dir=str(tmp_path)) is False
            assert Ranking.query.one().id == ranking.id

    def test_seed_replaces_data_and_validates_before_mutation(self, app, tmp_path):
        self._write_scenario(tmp_path)
        with app.app_context():
            assert seed_data(data_dir=str(tmp_path)) is True
            assert [scenario.name for scenario in Scenario.query.all()] == ["sample"]
            assert seed_data(data_dir=str(tmp_path)) is True
            assert Scenario.query.count() == 1

        (tmp_path / "invalid.json").write_text(
            json.dumps(
                {
                    "scenarioTitle": "Invalid",
                    "scenes": [
                        {"sceneId": 1, "aiLine": "First", "userCards": []},
                        {"sceneId": 1, "aiLine": "Duplicate", "userCards": []},
                    ],
                }
            ),
            encoding="utf-8",
        )
        with app.app_context():
            with pytest.raises(ValueError, match="중복된 sceneId"):
                seed_data(data_dir=str(tmp_path))
            assert [scenario.name for scenario in Scenario.query.all()] == ["sample"]

    def test_seed_rejects_dangling_next_scene(self, app, tmp_path):
        self._write_scenario(tmp_path, next_scene_id=2)
        with pytest.raises(ValueError, match="없는 다음 장면"):
            seed_data(data_dir=str(tmp_path))

    def test_seed_rejects_invalid_persisted_fields(self, app, tmp_path):
        (tmp_path / "sample.json").write_text(
            json.dumps(
                {
                    "scenarioTitle": "Sample",
                    "scenarioDescription": ["not", "text"],
                    "difficulty": 2,
                    "scenes": [],
                }
            ),
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="시나리오 데이터"):
            seed_data(data_dir=str(tmp_path))

    def test_seed_rejects_empty_directory(self, app, tmp_path):
        with pytest.raises(ValueError, match="JSON 파일이 없습니다"):
            seed_data(data_dir=str(tmp_path))

    def test_scenes_are_unique_within_a_scenario(self, app):
        with app.app_context():
            scenario = Scenario.query.filter_by(name="female-friend").one()
            db.session.add(
                Scene(
                    sceneId=1,
                    aiLine="Duplicate",
                    scenario=scenario,
                )
            )
            with pytest.raises(IntegrityError):
                db.session.commit()
            db.session.rollback()


class TestStaticFiles:
    """Test static file serving"""

    def test_index_page(self, client):
        """Test that index page is served"""
        response = client.get("/")
        assert response.status_code == 200

    def test_css_file(self, client):
        """Test that CSS file is served"""
        response = client.get("/style.css")
        assert response.status_code == 200

    def test_js_file(self, client):
        """Test that JavaScript file is served"""
        response = client.get("/simple-app.js")
        assert response.status_code == 200

    def test_missing_static_file_returns_not_found(self, client):
        response = client.get("/missing.js")
        assert response.status_code == 404
        assert response.get_json()["error"] == "Not Found"

    def test_api_root_returns_not_found_json(self, client):
        response = client.get("/api")
        assert response.status_code == 404
        assert response.get_json()["error"] == "Not Found"

    def test_extensionless_client_route_returns_index(self, client):
        response = client.get("/ranking")
        assert response.status_code == 200
        assert response.content_type.startswith("text/html")
