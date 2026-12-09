import os
import re

import yaml

# Resolve rules.yaml next to the backend package, whatever the working directory.
DEFAULT_RULES_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rules.yaml")

class LogClassifier:
    def __init__(self, rules_path: str = DEFAULT_RULES_PATH):
        self.rules = self._load_rules(rules_path)

    def _load_rules(self, path: str):
        try:
            with open(path) as f:
                data = yaml.safe_load(f)
                return data.get("rules", [])
        except (OSError, yaml.YAMLError, AttributeError) as e:  # missing, invalid or empty file
            print(f"Failed to load rules: {e}")
            return []

    def classify(self, log_content: str) -> str | None:
        for rule in self.rules:
            tag = rule.get("tag")
            patterns = rule.get("patterns", [])
            for pattern in patterns:
                # Rules are plain text, not regex ("make: ***" is not a valid regex).
                if re.search(re.escape(pattern), log_content, re.IGNORECASE):
                    return tag
        return "unknown"

classifier = LogClassifier()
