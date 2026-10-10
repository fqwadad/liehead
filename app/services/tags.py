def normalize_tags(values: list[str]) -> list[str]:
    """统一标签格式，保留首次输入的显示名称。"""
    if len(values) > 10:
        raise ValueError("每位候选人最多设置 10 个标签")
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in values:
        name = raw.strip()
        if not name or len(name) > 30 or any(ord(char) < 32 for char in name):
            raise ValueError("每个标签需为 1 至 30 个字符，且不能包含控制字符")
        if any(char in name for char in ("|", ",", "，")):
            raise ValueError("标签不能包含逗号或竖线")
        key = name.casefold()
        if len(key) > 30:
            raise ValueError("标签不能超过 30 个字符")
        if key not in seen:
            seen.add(key)
            normalized.append(name)
    return normalized
