import re

def strip_ansi_and_timestamps(log_content: str) -> str:
    # Strip ANSI escape codes
    ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
    clean_log = ansi_escape.sub('', log_content)
    
    # Strip common timestamps (e.g., [2023-01-01T12:00:00Z] or 2023-01-01 12:00:00)
    timestamp_pattern = re.compile(r'\[?\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?\]?\s*')
    clean_log = timestamp_pattern.sub('', clean_log)
    
    return clean_log

def extract_error_block(clean_log: str, lines_context: int = 5) -> str:
    lines = clean_log.splitlines()
    error_keywords = ["error", "exception", "failed", "traceback"]
    
    for i, line in enumerate(lines):
        if any(keyword in line.lower() for keyword in error_keywords):
            start = max(0, i - lines_context)
            end = min(len(lines), i + lines_context + 1)
            return "\n".join(lines[start:end])
    return clean_log[-500:] # Default to last 500 characters if no error found
