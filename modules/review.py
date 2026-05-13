import random
from copy import deepcopy
from datetime import datetime, timedelta

from . import storage


FEEDBACK_KNOWN = "known"
FEEDBACK_FUZZY = "fuzzy"
FEEDBACK_UNKNOWN = "unknown"
MAX_LEVEL = 7
SUCCESS_SAMPLE_RATE = 0.1
DEFAULT_INTERVAL_DAYS = [0, 1, 2, 4, 7, 15, 30, 60]
DEFAULT_INTERVAL_JITTER_DAYS = [0, 0, 0, 0, 0, 1, 3, 7]


class ReviewManager:
    def __init__(self, project_root, config: dict, logger=None):
        self.project_root = project_root
        self.config = config
        self.logger = logger

    def get_next_item(self, exclude_ids=None) -> tuple:
        exclude_ids = set(exclude_ids or [])
        records = storage.load_all_records(self.project_root, self.config, self.logger)
        if not records:
            return None, "empty"

        now = datetime.now().astimezone()
        normal_records = [
            record for record in records
            if record.get("id") not in exclude_ids and not is_success(record)
        ]
        success_records = [
            record for record in records
            if record.get("id") not in exclude_ids and is_success(record)
        ]

        if success_records and random.random() < SUCCESS_SAMPLE_RATE:
            success_records.sort(key=self._oldest_review_sort_key)
            return success_records[0], "success_sample"

        due_records = [record for record in normal_records if self._is_due(record, now)]
        if due_records:
            due_records.sort(key=self._due_sort_key)
            return due_records[0], "due"

        return None, "empty"

    def submit_feedback(self, record: dict, feedback: str) -> dict:
        updated = deepcopy(record)
        review = dict(updated.get("review") or {})
        level = clamp_level(review.get("level"))
        was_success = is_success(updated)

        if was_success:
            if feedback == FEEDBACK_KNOWN:
                level = MAX_LEVEL
                updated["success"] = True
            elif feedback == FEEDBACK_FUZZY:
                level = 3
                updated["success"] = False
            elif feedback == FEEDBACK_UNKNOWN:
                level = 1
                updated["success"] = False
        else:
            if feedback == FEEDBACK_KNOWN:
                level = min(level + 1, MAX_LEVEL)
            elif feedback == FEEDBACK_UNKNOWN:
                level = max(level - 1, 0)
            updated["success"] = level >= MAX_LEVEL

        now = datetime.now().astimezone()
        review["level"] = level
        review["review_count"] = int(review.get("review_count") or 0) + 1
        review["last_reviewed_at"] = now.isoformat(timespec="seconds")
        review["next_review_at"] = (
            None if updated["success"] else self._next_review_at(now, level).isoformat(timespec="seconds")
        )
        updated["review"] = review

        ok = storage.replace_record(updated.get("__source_path"), updated, self.logger)
        if self.logger:
            if ok:
                self.logger.info(
                    "Review updated %s: %s -> level %s",
                    updated.get("type"),
                    updated.get("text"),
                    level,
                )
            else:
                self.logger.error("Review update failed: %s", updated.get("text"))
        return updated

    def delete_record(self, record: dict) -> bool:
        ok = storage.delete_record(record.get("__source_path"), record.get("id"), self.logger)
        if self.logger:
            if ok:
                self.logger.info("Deleted review record %s: %s", record.get("type"), record.get("text"))
            else:
                self.logger.error("Delete review record failed: %s", record.get("text"))
        return ok

    def _is_due(self, record: dict, now: datetime) -> bool:
        if is_success(record):
            return False
        review = record.get("review") or {}
        next_review_at = review.get("next_review_at")
        if not next_review_at:
            return True
        parsed = parse_datetime(next_review_at)
        return parsed is not None and parsed <= now

    def _due_sort_key(self, record: dict):
        review = record.get("review") or {}
        next_review_at = parse_datetime(review.get("next_review_at"))
        created_at = parse_datetime(record.get("created_at")) or datetime.min.replace(tzinfo=datetime.now().astimezone().tzinfo)
        if next_review_at is None:
            return (0, created_at)
        return (1, next_review_at)

    def _oldest_review_sort_key(self, record: dict):
        review = record.get("review") or {}
        last_reviewed_at = parse_datetime(review.get("last_reviewed_at"))
        created_at = parse_datetime(record.get("created_at")) or datetime.min.replace(tzinfo=datetime.now().astimezone().tzinfo)
        return last_reviewed_at or created_at

    def _next_review_at(self, now: datetime, level: int) -> datetime:
        intervals = normalized_intervals(self.config)
        level = clamp_level(level)
        days = intervals[level]

        if days <= 0:
            return now + timedelta(minutes=10)

        jitter = normalized_jitter_days(self.config)[level]
        if jitter > 0:
            days += random.randint(-jitter, jitter)
            days = max(1, days)

        return now + timedelta(days=days)


def is_success(record: dict) -> bool:
    return bool(record.get("success", False))


def clamp_level(value) -> int:
    try:
        level = int(value or 0)
    except (TypeError, ValueError):
        level = 0
    return max(0, min(level, MAX_LEVEL))


def normalized_intervals(config: dict) -> list:
    raw_intervals = config.get("review", {}).get("interval_days") or DEFAULT_INTERVAL_DAYS
    intervals = []
    for item in raw_intervals:
        try:
            intervals.append(float(item))
        except (TypeError, ValueError):
            continue

    if not intervals:
        intervals = list(DEFAULT_INTERVAL_DAYS)

    while len(intervals) <= MAX_LEVEL:
        default_index = len(intervals)
        if default_index < len(DEFAULT_INTERVAL_DAYS):
            intervals.append(DEFAULT_INTERVAL_DAYS[default_index])
        else:
            intervals.append(intervals[-1] * 2)

    return intervals[: MAX_LEVEL + 1]


def normalized_jitter_days(config: dict) -> list:
    raw_jitters = config.get("review", {}).get("interval_jitter_days") or DEFAULT_INTERVAL_JITTER_DAYS
    jitters = []
    for item in raw_jitters:
        try:
            jitters.append(max(0, int(item)))
        except (TypeError, ValueError):
            jitters.append(0)

    while len(jitters) <= MAX_LEVEL:
        default_index = len(jitters)
        if default_index < len(DEFAULT_INTERVAL_JITTER_DAYS):
            jitters.append(DEFAULT_INTERVAL_JITTER_DAYS[default_index])
        else:
            jitters.append(0)

    return jitters[: MAX_LEVEL + 1]


def parse_datetime(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=datetime.now().astimezone().tzinfo)
    return parsed
