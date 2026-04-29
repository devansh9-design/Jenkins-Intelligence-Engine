import yaml
import re
from typing import Optional

class LogClassifier:
    def __init__(self, rules_path: str = "rules.yaml"):
        self.rules = self._load_rules(rules_path)

    def _load_rules(self, path: str):
        try:
            with open(path, "r") as f:
                data = yaml.safe_load(f)
                return data.get("rules", [])
        except Exception as e:
            print(f"Failed to load rules: {e}")
            return []

    def classify(self, log_content: str) -> Optional[str]:
        for rule in self.rules:
            tag = rule.get("tag")
            patterns = rule.get("patterns", [])
            for pattern in patterns:
                if re.search(pattern, log_content, re.IGNORECASE):
                    return tag
        return "unknown"

classifier = LogClassifier()
