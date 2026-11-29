import re

VALUES = {
    word: value
    for value, word in enumerate(
        (
            "zero one two three four five six seven eight nine ten eleven twelve "
            "thirteen fourteen fifteen sixteen seventeen eighteen nineteen"
        ).split()
    )
}
VALUES.update(
    {
        word: value * 10
        for value, word in enumerate(
            "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2
        )
    }
)
ORDINALS = set(
    (
        "first second third fourth fifth sixth seventh eighth ninth tenth eleventh "
        "twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth "
        "nineteenth twentieth thirtieth fortieth fiftieth sixtieth seventieth "
        "eightieth ninetieth hundredth thousandth"
    ).split()
)


def _under_hundred(tokens: list[str], start: int) -> tuple[int, int]:
    if start >= len(tokens) or tokens[start] not in VALUES:
        return 0, start
    value = VALUES[tokens[start]]
    end = start + 1
    if value >= 20 and end < len(tokens) and 0 < VALUES.get(tokens[end], 0) < 10:
        value += VALUES[tokens[end]]
        end += 1
    return value, end


def _under_thousand(tokens: list[str], start: int) -> tuple[int, int]:
    value, end = _under_hundred(tokens, start)
    if tokens[start : start + 2] == ["a", "hundred"]:
        value, end = 1, start + 1
    if 0 < value < 100 and end < len(tokens) and tokens[end] == "hundred":
        value *= 100
        end += 1
        tail = end + (end < len(tokens) and tokens[end] == "and")
        remainder, final = _under_hundred(tokens, tail)
        return (value + remainder, final) if final > tail else (value, end)
    return value, end


def words(text: str) -> list[str]:
    text = text.lower()
    matches = list(re.finditer(r"[^\W_]+", text))
    tokens = [match[0] for match in matches]
    result = []
    start = 0
    while start < len(tokens):
        value, end = _under_thousand(tokens, start)
        if tokens[start : start + 2] == ["a", "thousand"]:
            value, end = 1, start + 1
        if (
            end > start
            and 0 < value < 1000
            and end < len(tokens)
            and tokens[end] == "thousand"
        ):
            value *= 1000
            end += 1
            tail = end + (end < len(tokens) and tokens[end] == "and")
            remainder, final = _under_thousand(tokens, tail)
            if final > tail and value + remainder <= 999999:
                value += remainder
                end = final
        ordinal = end
        if (
            end > start
            and end + 1 < len(tokens)
            and tokens[end - 1] in ("hundred", "thousand")
            and tokens[end] == "and"
            and text[matches[end - 1].end() : matches[end].start()].isspace()
            and text[matches[end].end() : matches[end + 1].start()].isspace()
        ):
            ordinal += 1
        if end == start:
            result.append(tokens[start])
            start += 1
        elif ordinal < len(tokens) and tokens[ordinal] in ORDINALS:
            # Ordinal words must not become cardinal numbers.
            result.extend(tokens[start : ordinal + 1])
            start = ordinal + 1
        else:
            result.append(str(value))
            start = end
    return result
