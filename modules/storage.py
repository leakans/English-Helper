import json
import uuid
from copy import deepcopy
from datetime import datetime
from pathlib import Path


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def resolve_path(project_root: Path, configured_path: str) -> Path:
    path = Path(configured_path)
    if path.is_absolute():
        return path
    return project_root / path


def ensure_storage(project_root: Path, config: dict, logger=None) -> None:
    for path in get_storage_paths(project_root, config).values():
        ensure_json_array(path, logger)
        migrate_record_defaults(path, logger)


def get_storage_paths(project_root: Path, config: dict) -> dict:
    storage_config = config.get("storage", {})
    return {
        "vocab": resolve_path(project_root, storage_config.get("vocab_path", "data/vocab.json")),
        "sentences": resolve_path(
            project_root,
            storage_config.get("sentences_path", "data/sentences.json"),
        ),
    }


def ensure_json_array(path: Path, logger=None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        write_json_array(path, [])
        return

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        backup_corrupt_json(path, logger)
        write_json_array(path, [])
        return

    if not isinstance(data, list):
        if logger:
            logger.error("JSON file is not an array: %s", path)
        backup_corrupt_json(path, logger)
        write_json_array(path, [])


def read_json_array(path: Path, logger=None) -> list:
    ensure_json_array(path, logger)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        backup_corrupt_json(path, logger)
        write_json_array(path, [])
        return []

    if not isinstance(data, list):
        backup_corrupt_json(path, logger)
        write_json_array(path, [])
        return []
    return data


def migrate_record_defaults(path: Path, logger=None) -> None:
    records = read_json_array(path, logger)
    changed = False
    for record in records:
        if not isinstance(record, dict):
            continue
        if "success" not in record:
            record["success"] = False
            changed = True

    if changed:
        write_json_array(path, records)
        if logger:
            logger.info("Migrated record defaults in %s", path)


def write_json_array(path: Path, data: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def backup_corrupt_json(path: Path, logger=None) -> None:
    if not path.exists():
        return
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = path.with_name(f"{path.stem}.bak.{timestamp}{path.suffix}")
    path.rename(backup_path)
    if logger:
        logger.error("JSON parse failed. Backed up %s to %s", path, backup_path)


def save_explanation(project_root: Path, config: dict, explanation: dict, logger=None) -> dict:
    text_type = explanation.get("type") or "word"
    text = (explanation.get("text") or "").strip()
    if not text:
        return {"status": "error", "message": "当前解释结果没有可保存的原文。"}

    paths = get_storage_paths(project_root, config)
    target_path = paths["sentences"] if text_type == "sentence" else paths["vocab"]
    records = read_json_array(target_path, logger)
    key = normalize_text_key(text)

    for record in records:
        if normalize_text_key(record.get("text", "")) == key:
            if logger:
                logger.info("Save skipped, duplicate %s: %s", text_type, text)
            return {"status": "existing", "record": record}

    timestamp = now_iso()
    record = {
        "id": uuid.uuid4().hex,
        "type": text_type,
        "text": text,
        "created_at": timestamp,
        "updated_at": timestamp,
        "success": False,
        "explanation": deepcopy(explanation),
        "review": {
            "level": 0,
            "review_count": 0,
            "last_reviewed_at": None,
            "next_review_at": None,
        },
        "tags": [],
    }

    records.append(record)
    write_json_array(target_path, records)
    if logger:
        logger.info("Saved %s: %s", text_type, text)
    return {"status": "saved", "record": record}


def normalize_text_key(text: str) -> str:
    return (text or "").strip().lower()


def load_all_records(project_root: Path, config: dict, logger=None) -> list:
    records = []
    for store_name, path in get_storage_paths(project_root, config).items():
        for record in read_json_array(path, logger):
            if not isinstance(record, dict):
                continue
            item = deepcopy(record)
            item["__source_store"] = store_name
            item["__source_path"] = str(path)
            records.append(item)
    return records


def replace_record(source_path: str, updated_record: dict, logger=None) -> bool:
    if not source_path:
        if logger:
            logger.error("Cannot replace record without source path: %s", updated_record.get("text"))
        return False

    path = Path(source_path)
    records = read_json_array(path, logger)
    record_id = updated_record.get("id")
    if not record_id:
        return False

    clean_record = deepcopy(updated_record)
    for key in list(clean_record.keys()):
        if key.startswith("__"):
            clean_record.pop(key)
    clean_record["updated_at"] = now_iso()

    for index, record in enumerate(records):
        if isinstance(record, dict) and record.get("id") == record_id:
            records[index] = clean_record
            write_json_array(path, records)
            return True

    return False


def delete_record(source_path: str, record_id: str, logger=None) -> bool:
    if not source_path or not record_id:
        if logger:
            logger.error("Cannot delete record without source path or id")
        return False

    path = Path(source_path)
    records = read_json_array(path, logger)
    kept_records = [
        record for record in records
        if not (isinstance(record, dict) and record.get("id") == record_id)
    ]

    if len(kept_records) == len(records):
        return False

    write_json_array(path, kept_records)
    return True
