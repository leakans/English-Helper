import json
import random
from pathlib import Path

# Global configuration
N = 5
INPUT_JSON_PATH = r"C:\path\to\input.json"
OUTPUT_JSON_PATH = r"C:\path\to\output.json"


def load_items(path: Path) -> list:
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError("Input JSON must be a list of objects.")
    return data


def main() -> None:
    input_path = Path(INPUT_JSON_PATH)
    output_path = Path(OUTPUT_JSON_PATH)

    items = load_items(input_path)
    if N > len(items):
        raise ValueError(f"N ({N}) is greater than item count ({len(items)}).")

    picked = random.sample(items, N)
    for idx, item in enumerate(picked, start=1):
        if not isinstance(item, dict):
            raise ValueError("Each item must be an object (dict).")
        item["id"] = idx

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(picked, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
