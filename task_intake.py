"""Classify short, user-authored findings. Classification never grants access."""

import re
from pathlib import Path

ROLES = ("research", "creative", "technical", "resolve", "release")
CAPACITY = {"resolve": 1, "mlx": 1, "media": 2, "ffmpeg": 2, "git": 1}
HOST = r"\b(?:da\s*vinci|resolve|fairlight)\b"


def pause_request(text):
    s = text.casefold().replace("’", "'")
    return bool(
        (
            re.search(HOST, s)
            and re.search(
                r"\b(?:pause|hold|stop|leave|avoid|never|do not|don't|dont)\b",
                s,
            )
        )
        or re.search(
            r"\bno\s+(?:live\s+|more\s+|access to\s+|touching\s+|using\s+|opening\s+)*"
            + HOST,
            s,
        )
        or re.search(
            HOST + r"\s+(?:is\s+)?(?:off limits|paused|on hold|hands off)\b", s
        )
        or re.search(r"\b(?:continue everything offline|offline only)\b", s)
    )


def classify(text):
    s = text.casefold()
    resources = set()
    if re.search(r"\b(qwen|mlx)\b", s):
        resources.add("mlx")
    if re.search(r"\b(drive|footage|media)\b", s):
        resources.add("media")
    if "ffmpeg" in s:
        resources.add("ffmpeg")
    if re.search(r"\b(publish|push|commit|release)\b", s):
        resources.add("git")
    if re.search(HOST, s) or re.search(
        r"\b(?:apply (?:the )?(?:grade|lut|look)|switch projects?|edit (?:the )?timeline|start rendering|open (?:the )?project|render timeline|apply (?:the )?transition)\b",
        s,
    ):
        resources.add("resolve")
    if re.search(
        r"\b(stuck|hangs?|crash\w*|conflict\w*|offline media|missing media|data loss)\b",
        s,
    ):
        role, priority = "technical", 0
    elif re.search(
        r"\b(exposure|highlights?|clipping|waveforms?|skin tone|broken|mismatch|defect|bug)\b",
        s,
    ):
        role, priority = "technical", 1
    elif "git" in resources:
        role, priority = "release", 4
    elif re.search(
        r"\b(study|research|learn|tutorials?|reference|analyze links?)\b|https?://", s
    ):
        role, priority = "research", 3
    elif re.search(r"\b(docs|documentation|cleanup|maintenance)\b", s):
        role, priority = "technical", 4
    elif resources or re.search(r"\b(test|build|implement|scan|diagnose)\b", s):
        role, priority = "technical", 2
    else:
        role, priority = "creative", 2
    return role, priority, resources


def resource_key(name):
    if name not in CAPACITY:
        raise ValueError("Unknown resource")
    if name == "git":
        return "git:" + str(Path(__file__).resolve().parent)
    return name


def review_only(text):
    """Only the director supplies normalized review briefs. No action-taking tools."""
    return bool(
        re.match(
            r"^(?:review|assess|analy[sz]e|study|research|compare|evaluate|inspect|check|suggest|propose|critique)\b",
            text,
            re.I,
        )
        and not re.search(
            r"\b(?:edit|write|save|rename|move|create|change|delete|remove|overwrite|erase|publish|push|commit|release|export|upload|send|install|download|render|run|execute|apply|modify|replace|deploy|purchase|post)\b|https?://",
            text,
            re.I,
        )
    )
