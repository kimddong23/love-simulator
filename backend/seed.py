import argparse
import json
import os

from app import Choice, Ranking, Scenario, Scene, app, db

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATA_DIR = os.path.join(os.path.dirname(BASE_DIR), "data")


def _is_integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _is_valid_string(value, maximum_length, required=False):
    if value is None and not required:
        return True
    return (
        isinstance(value, str)
        and (not required or bool(value.strip()))
        and len(value) <= maximum_length
    )


def load_seed_data(data_dir=DEFAULT_DATA_DIR):
    """Read and validate every scenario file before changing the database."""
    try:
        file_names = sorted(
            file_name
            for file_name in os.listdir(data_dir)
            if file_name.endswith(".json")
        )
    except OSError as error:
        raise ValueError(f"시나리오 디렉터리를 읽을 수 없습니다: {error}") from error

    if not file_names:
        raise ValueError("시나리오 JSON 파일이 없습니다.")

    scenarios = []
    for file_name in file_names:
        scenario_name = file_name[:-5]
        if not _is_valid_string(scenario_name, 80, required=True):
            raise ValueError(f"'{file_name}'의 시나리오 이름이 잘못되었습니다.")

        path = os.path.join(data_dir, file_name)
        try:
            with open(path, "r", encoding="utf-8") as source:
                data = json.load(source)
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"'{file_name}'을 읽을 수 없습니다: {error}") from error

        if not isinstance(data, dict):
            raise ValueError(f"'{file_name}'은 JSON 객체여야 합니다.")
        title = data.get("scenarioTitle")
        description = data.get("scenarioDescription", "")
        difficulty = data.get("difficulty", 2)
        scenes = data.get("scenes")
        if (
            not _is_valid_string(title, 120, required=True)
            or not _is_valid_string(description, 500)
            or not _is_integer(difficulty)
            or not 1 <= difficulty <= 5
            or not isinstance(scenes, list)
        ):
            raise ValueError(f"'{file_name}'의 시나리오 데이터가 잘못되었습니다.")

        scene_ids = set()
        validated_scenes = []
        for scene in scenes:
            if (
                not isinstance(scene, dict)
                or not _is_integer(scene.get("sceneId"))
                or scene["sceneId"] <= 0
            ):
                raise ValueError(f"'{file_name}'에 잘못된 장면이 있습니다.")
            scene_id = scene["sceneId"]
            if scene_id in scene_ids:
                raise ValueError(
                    f"'{file_name}'에 중복된 sceneId가 있습니다: {scene_id}"
                )
            if not _is_valid_string(scene.get("aiLine"), 10_000, required=True):
                raise ValueError(
                    f"'{file_name}'의 sceneId {scene_id}에 aiLine이 없습니다."
                )
            if not _is_valid_string(scene.get("characterMood"), 50):
                raise ValueError(
                    f"'{file_name}'의 sceneId {scene_id} 감정 데이터가 잘못되었습니다."
                )
            if not _is_valid_string(scene.get("characterImage"), 100):
                raise ValueError(
                    f"'{file_name}'의 sceneId {scene_id} 이미지 데이터가 잘못되었습니다."
                )
            scene_ids.add(scene_id)
            cards = scene.get("userCards", [])
            if not isinstance(cards, list):
                raise ValueError(
                    f"'{file_name}'의 sceneId {scene_id} 선택지가 잘못되었습니다."
                )
            validated_scenes.append((scene, cards))

        for scene, cards in validated_scenes:
            for card in cards:
                if (
                    not isinstance(card, dict)
                    or not _is_valid_string(card.get("text"), 10_000, required=True)
                    or not _is_integer(card.get("nextSceneId"))
                    or not _is_integer(card.get("favorability"))
                ):
                    raise ValueError(
                        f"'{file_name}'의 sceneId {scene['sceneId']} 선택지가 잘못되었습니다."
                    )
                next_scene_id = card["nextSceneId"]
                if next_scene_id != 999 and next_scene_id not in scene_ids:
                    raise ValueError(
                        f"'{file_name}'의 sceneId {scene['sceneId']}가 없는 다음 장면을 참조합니다: {next_scene_id}"
                    )

        scenarios.append(
            {
                "name": scenario_name,
                "title": title,
                "description": description,
                "difficulty": difficulty,
                "scenes": validated_scenes,
            }
        )
    return scenarios


def seed_data(reset=True, data_dir=DEFAULT_DATA_DIR):
    """Validate scenario files, then atomically replace rows when requested."""
    with app.app_context():
        db.create_all()
        has_scenarios = db.session.query(Scenario.id).first() is not None
        has_rankings = db.session.query(Ranking.id).first() is not None
        db.session.rollback()
        if not reset and (has_scenarios or has_rankings):
            return False

        scenarios = load_seed_data(data_dir)
        try:
            with db.session.begin():
                db.session.query(Choice).delete()
                db.session.query(Scene).delete()
                db.session.query(Scenario).delete()
                db.session.query(Ranking).delete()

                for data in scenarios:
                    scenario = Scenario(
                        name=data["name"],
                        title=data["title"],
                        description=data["description"],
                        difficulty=data["difficulty"],
                    )
                    db.session.add(scenario)
                    for scene_data, cards in data["scenes"]:
                        scene = Scene(
                            sceneId=scene_data["sceneId"],
                            aiLine=scene_data["aiLine"],
                            character_mood=scene_data.get("characterMood"),
                            characterImage=scene_data.get("characterImage"),
                            scenario=scenario,
                        )
                        db.session.add(scene)
                        for card in cards:
                            db.session.add(
                                Choice(
                                    text=card["text"],
                                    nextSceneId=card["nextSceneId"],
                                    favorability=card["favorability"],
                                    scene=scene,
                                )
                            )
        except Exception:
            db.session.rollback()
            raise
    return True


def seed_if_empty(data_dir=DEFAULT_DATA_DIR):
    with app.app_context():
        db.create_all()
        has_scenarios = db.session.query(Scenario.id).first() is not None
        has_rankings = db.session.query(Ranking.id).first() is not None
        db.session.rollback()
    if has_scenarios or has_rankings:
        return False
    return seed_data(reset=True, data_dir=data_dir)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--if-empty", action="store_true")
    args = parser.parse_args()
    seed_data(reset=not args.if_empty)
