"""Pure formatting functions that convert API response dicts into human-readable strings."""

from __future__ import annotations

import unicodedata

from typing import Any


def format_translation(
    response: dict[str, Any],
    source_text: str | None = None,
    breakdown_asked: bool = False,
) -> str:
    """Format a translation API response into a readable string.

    Expected response shape:
        {
            "translation": "...",
            "transliteration": "..." | null,
            "transcription": "..." | null,
            "breakdown": {...} | null,
            "metadata": {
                "source_language": "English",
                "target_language": "French",
                "level": "beginner",
                "level_description": "...",
                "mood": "Casual",
                "provider": "gemini",
                "model": "gemini-2.5-flash",
                "processing_time_ms": 1250,
            },
            "session_id": "..." | null,
        }

    ``source_text`` is the text as sent, which the breakdown's English spans
    point into. ``breakdown_asked`` says the request asked for the breakdown,
    so a response without one says why it might be missing.
    """
    lines: list[str] = []

    lines.append(f"Translation: {response['translation']}")

    if response.get("transliteration"):
        lines.append(f"Transliteration: {response['transliteration']}")

    if response.get("transcription"):
        lines.append(f"Transcription: {response['transcription']}")

    metadata = response.get("metadata", {})
    if metadata:
        level = metadata.get("level", "")
        level_desc = metadata.get("level_description", "")
        if level and level_desc:
            lines.append(f"Level: {level} ({level_desc})")
        elif level:
            lines.append(f"Level: {level}")

        if metadata.get("mood"):
            lines.append(f"Mood: {metadata['mood']}")

        if metadata.get("mode"):
            lines.append(f"Mode: {metadata['mode']}")

        provider = metadata.get("provider", "")
        model = metadata.get("model", "")
        if provider and model:
            lines.append(f"Provider: {provider} / {model}")
        elif provider:
            lines.append(f"Provider: {provider}")

        if metadata.get("processing_time_ms") is not None:
            lines.append(f"Processing time: {metadata['processing_time_ms']:.0f}ms")

    breakdown = response.get("breakdown")
    if breakdown:
        lines.append("")
        lines.extend(
            format_breakdown(
                breakdown,
                response.get("translation", ""),
                source_text=source_text,
                transliteration=response.get("transliteration"),
            )
        )
    elif breakdown_asked:
        lines.append("")
        lines.append(
            "Breakdown: none. It failed or ran past its budget, the source is over "
            "1,500 characters, or the model has no groups and align lines."
        )

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Sentence breakdown (French)
# ---------------------------------------------------------------------------

# Unit fields shown as columns; every other field becomes a note.
_UNIT_COLUMNS = ("spans", "kind", "lemma", "pos")
# Notes in the order the card reads them; fields not listed follow, sorted.
_NOTE_ORDER = (
    "tense",
    "person",
    "verb_form",
    "role",
    "reflexive",
    "subject",
    "trigger",
    "expletive",
)


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _cut(text: str, spans: list[list[int]]) -> str:
    """The text under each span, gaps shown as an ellipsis (*n' … pas*)."""
    return " … ".join(text[start:end] for start, end in spans)


def _unit_notes(unit: dict[str, Any], units: list[dict[str, Any]], text: str) -> str:
    keys = [k for k in _NOTE_ORDER if k in unit]
    keys += sorted(k for k in unit if k not in _UNIT_COLUMNS and k not in _NOTE_ORDER)
    notes: list[str] = []
    for key in keys:
        value = unit[key]
        if value is True:
            notes.append(key)
        elif value is False or value is None:
            continue
        elif key == "subject" and isinstance(value, int) and 0 <= value < len(units):
            head = _cut(text, units[value].get("spans", []))
            notes.append(f"subject=#{value} {head}")
        elif key in ("tense", "person", "verb_form"):
            notes.append(str(value))
        else:
            notes.append(f"{key}={value}")
    return " ".join(notes)


def format_breakdown(
    breakdown: dict[str, Any],
    translation: str,
    source_text: str | None = None,
    transliteration: str | None = None,
) -> list[str]:
    """The sentence breakdown as lines: the sentence with each chunk in brackets,
    each chunk's English and respelling, and a table of the units.

    Spans count Unicode code points in NFC, so every text is normalized before
    it is cut. A chunk's ``eng`` points into the source as sent, ``tr`` into the
    transliteration, and every other span into the translation.
    """
    text = _nfc(translation)
    source = _nfc(source_text) if source_text else None
    translit = _nfc(transliteration) if transliteration else None
    units: list[dict[str, Any]] = breakdown.get("units") or []
    chunks: list[dict[str, Any]] = breakdown.get("chunks") or []

    lines = [
        f"Breakdown: expressions {breakdown.get('expressions', '?')}, "
        f"alignment {breakdown.get('alignment', '?')}"
    ]

    marked: list[str] = []
    pos = 0
    for chunk in sorted(chunks, key=lambda c: c["span"][0]):
        start, end = chunk["span"]
        marked.append(text[pos:start])
        marked.append(f"[{text[start:end]}]")
        pos = end
    marked.append(text[pos:])
    lines.append("  " + "".join(marked))

    lines.append("  Chunks:")
    for number, chunk in enumerate(chunks, 1):
        start, end = chunk["span"]
        eng = chunk.get("eng")
        if eng is None:
            gloss = "(no pair)"
        elif not eng:
            gloss = "(not translated)"
        elif source is None:
            gloss = f"(English at {eng})"
        else:
            gloss = f'"{_cut(source, eng)}"'
        extras: list[str] = []
        if chunk.get("eng_differs"):
            extras.append("English tense differs")
        tr = chunk.get("tr")
        if tr and translit:
            extras.append(translit[tr[0] : tr[1]])
        held = ", ".join(str(u) for u in chunk.get("units", []))
        line = f"    {number}. {text[start:end]} — {gloss}"
        if extras:
            line += " · " + " · ".join(extras)
        lines.append(f"{line}  (units {held})")

    if units:
        rows = [("#", "text", "kind", "lemma", "pos", "notes")]
        for index, unit in enumerate(units):
            rows.append(
                (
                    str(index),
                    _cut(text, unit.get("spans") or []),
                    str(unit.get("kind", "")),
                    str(unit.get("lemma", "")),
                    str(unit.get("pos", "")),
                    _unit_notes(unit, units, text),
                )
            )
        widths = [max(len(row[col]) for row in rows) for col in range(5)]
        lines.append("  Units:")
        for row in rows:
            cells = "  ".join(row[col].ljust(widths[col]) for col in range(5))
            lines.append(f"    {cells}  {row[5]}".rstrip())

    return lines


def format_language_list(response: dict[str, Any]) -> str:
    """Format a /languages/details response into a readable string.

    Expected response shape:
        {
            "languages": [
                {
                    "code": "fra",
                    "name": "French",
                    "can_be_source": true,
                    "can_be_target": true,
                    "supports_transliteration": false,
                    "levels": [{"code": "beginner", "display_name": "Beginner", ...}, ...],
                    "moods": [{"code": "casual", "display_name": "Casual", ...}, ...],
                }
            ],
            "total_count": 5,
        }
    """
    languages = response.get("languages", [])
    if not languages:
        return "No languages available."

    lines: list[str] = ["Supported Languages:", ""]

    for lang in languages:
        lines.append(f"{lang['name']} ({lang['code']})")

        # Levels
        levels = lang.get("levels", [])
        if levels:
            level_names = [lv.get("display_name", lv.get("code", "")) for lv in levels]
            lines.append(f"  Levels: {', '.join(level_names)}")

        # Moods
        moods = lang.get("moods", [])
        if moods:
            mood_names = [m.get("display_name", m.get("code", "")) for m in moods]
            lines.append(f"  Moods: {', '.join(mood_names)}")

        # Modes
        modes = lang.get("modes", [])
        if modes:
            mode_names = [m.get("display_name", m.get("code", "")) for m in modes]
            lines.append(f"  Modes: {', '.join(mode_names)}")

        # Source/target
        roles: list[str] = []
        if lang.get("can_be_source"):
            roles.append("source")
        if lang.get("can_be_target"):
            roles.append("target")
        if roles:
            lines.append(f"  Can be: {', '.join(roles)}")

        lines.append("")  # blank line between languages

    return "\n".join(lines).rstrip()


def format_language_detail(language: dict[str, Any]) -> str:
    """Format a single /languages/{code} response into a readable string.

    Same shape as one entry in the /languages/details response.
    """
    lines: list[str] = [f"{language['name']} ({language['code']})", ""]

    # Levels with descriptions
    levels = language.get("levels", [])
    if levels:
        lines.append("Proficiency Levels:")
        for lv in levels:
            name = lv.get("display_name", lv.get("code", ""))
            desc = lv.get("description", "")
            if desc:
                lines.append(f"  {name}: {desc}")
            else:
                lines.append(f"  {name}")
        lines.append("")

    # Moods with descriptions
    moods = language.get("moods", [])
    if moods:
        lines.append("Moods:")
        for m in moods:
            name = m.get("display_name", m.get("code", ""))
            desc = m.get("description", "")
            default_marker = " (default)" if m.get("is_default") else ""
            if desc:
                lines.append(f"  {name}{default_marker}: {desc}")
            else:
                lines.append(f"  {name}{default_marker}")
        lines.append("")

    # Modes with descriptions
    modes = language.get("modes", [])
    if modes:
        lines.append("Modes:")
        for m in modes:
            name = m.get("display_name", m.get("code", ""))
            desc = m.get("description", "")
            default_marker = " (default)" if m.get("is_default") else ""
            if desc:
                lines.append(f"  {name}{default_marker}: {desc}")
            else:
                lines.append(f"  {name}{default_marker}")
        lines.append("")

    # Source/target
    roles: list[str] = []
    if language.get("can_be_source"):
        roles.append("source")
    if language.get("can_be_target"):
        roles.append("target")
    if roles:
        lines.append(f"Can be used as: {', '.join(roles)}")

    return "\n".join(lines)


def format_comparison(
    text: str,
    language_name: str,
    mood: str,
    results: list[dict[str, Any]],
    mode: str | None = None,
) -> str:
    """Format a side-by-side comparison of translations at all proficiency levels.

    Args:
        text: The original source text.
        language_name: Human-readable language name (e.g. "French").
        mood: The mood used for all translations.
        results: List of dicts with keys:
            - level: str (level code)
            - ok: bool
            - result: dict (translation response, if ok)
            - error: str (error message, if not ok)
        mode: The mode used for all translations (e.g. "spoken", "written").
            Omitted from the header when None or "written".
    """
    header = f"Language: {language_name} | Mood: {mood.capitalize()}"
    if mode and mode != "written":
        header += f" | Mode: {mode.capitalize()}"

    lines: list[str] = [
        f'Comparing translations of: "{text}"',
        header,
        "",
    ]

    for entry in results:
        level = entry["level"].capitalize()
        lines.append(f"── {level} ──")

        if not entry["ok"]:
            lines.append(f"  Error: {entry['error']}")
        else:
            result = entry["result"]
            lines.append(result.get("translation", "(no translation)"))

            if result.get("transliteration"):
                lines.append(f"  Transliteration: {result['transliteration']}")

            metadata = result.get("metadata", {})
            processing_time = metadata.get("processing_time_ms")
            if processing_time is not None:
                lines.append(f"  ({processing_time:.0f}ms)")

        lines.append("")

    return "\n".join(lines).rstrip()


# ---------------------------------------------------------------------------
# Word card (French)
# ---------------------------------------------------------------------------

# Why a unit has no Here, in words (the backend's `why` codes).
_WHY = {
    "one_meaning": "one meaning: nothing to pick",
    "below_threshold": "the pick was unsure (below the threshold)",
    "not_checked": "not checked: the pick or the gloss failed, or wasn't sent",
    "no_fit": "no sense fits (role table)",
    "not_picked": "not picked: the pick never sees this kind of word",
    "in_expression": "a word of the expression above",
    "negation": "a negation: a grammar note, no entry",
    "not_looked_up": "not looked up: a name or a number",
    "no_entry": "no entry and no gloss",
}
_GENDER = {"m": "masculine", "f": "feminine"}
# An entry's senses past this many are counted, not printed.
_MAX_SENSES = 40


def _senses(entry: dict[str, Any]) -> list[tuple[int, dict[str, Any], dict[str, Any]]]:
    """Every sense of an entry, numbered across its readings: (n, reading, sense)."""
    out = []
    n = 0
    for reading in entry.get("readings") or []:
        for sense in reading.get("senses") or []:
            n += 1
            out.append((n, reading, sense))
    return out


def _sense_text(sense: dict[str, Any]) -> str:
    parts = []
    if sense.get("tags"):
        parts.append(f"[{', '.join(sense['tags'])}]")
    if sense.get("parent"):
        parts.append(f"({sense['parent']})")
    parts.append(str(sense.get("gloss", "")))
    return " ".join(parts)


def _find_sense(
    entries: list[dict[str, Any]], sense_id: str
) -> tuple[dict[str, Any], int, dict[str, Any]] | None:
    for entry in entries:
        for n, _reading, sense in _senses(entry):
            if sense.get("id") == sense_id:
                return entry, n, sense
    return None


def _here_line(unit: dict[str, Any], entries: list[dict[str, Any]]) -> str:
    here = unit.get("here")
    if here is None:
        why = str(unit.get("why") or "")
        return f"Here: none — {_WHY.get(why, why or 'no reason given')}"
    if here.get("sense") is None:
        return f'Here: "{here.get("gloss", "")}" — written for this tap, not stored'
    found = _find_sense(entries, here["sense"])
    if found is None:
        what = f"sense {here['sense']} (not in the entries shown)"
    else:
        entry, n, sense = found
        what = f"{entry['lemma']} {n}. {_sense_text(sense)}"
    if here.get("by") == "rule":
        return f"Here: {what} — by rule"
    return f"Here: {what} — picked, p {float(here.get('p', 0.0)):.2f}"


def _entry_lines(
    entry: dict[str, Any], here_sense: str | None, indent: str
) -> list[str]:
    readings = entry.get("readings") or []
    sources = sorted({str(r.get("source", "?")) for r in readings})
    lines = [f"{indent}{entry['lemma']} ({entry['pos']}) · {', '.join(sources)}"]
    senses = _senses(entry)
    several = len(readings) > 1
    last_reading: dict[str, Any] | None = None
    for n, reading, sense in senses[:_MAX_SENSES]:
        if several and reading is not last_reading:
            head = [f"reading {readings.index(reading) + 1}"]
            genders = [_GENDER.get(g, g) for g in reading.get("gender") or []]
            if genders:
                head.append(" or ".join(genders))
            if reading.get("ipa"):
                head.append(str(reading["ipa"]))
            lines.append(f"{indent}  {', '.join(head)}:")
            last_reading = reading
        mark = "▸" if here_sense is not None and sense.get("id") == here_sense else " "
        extra = "" if sense.get("pick", True) else "  (kept out of the pick)"
        lines.append(f"{indent}  {mark} {n}. {_sense_text(sense)}{extra}")
    if len(senses) > _MAX_SENSES:
        lines.append(f"{indent}    … {len(senses) - _MAX_SENSES} more senses")
    return lines


def _card_unit_lines(unit: dict[str, Any], text: str, indent: str) -> list[str]:
    form = _cut(text, unit.get("spans") or [])
    head = f"{indent}[{form}] {unit.get('lemma', '')}"
    if unit.get("pos"):
        head += f" ({unit['pos']})"
    if unit.get("kind") and unit["kind"] != "word":
        head += f" · {unit['kind']}"
    lines = [head]
    entries = [e for e in [unit.get("entry"), *(unit.get("also") or [])] if e]
    if unit.get("negation"):
        lines.append(f"{indent}  Note: {unit['negation']}")
    lines.append(f"{indent}  {_here_line(unit, entries)}")
    here = unit.get("here") or {}
    for number, entry in enumerate(entries):
        if number == 1:
            lines.append(f"{indent}  Also opened:")
        lines.extend(_entry_lines(entry, here.get("sense"), indent + "  "))
    for word in unit.get("words") or []:
        lines.extend(_card_unit_lines(word, text, indent + "    "))
    return lines


def _server_timing(header: str | None) -> str | None:
    """'read;dur=12.0, pick;dur=240.5' as 'read 12 ms · pick 240 ms'."""
    if not header:
        return None
    parts = []
    for item in header.split(","):
        name, _, rest = item.strip().partition(";")
        dur = rest.partition("dur=")[2]
        try:
            parts.append(f"{name} {float(dur):.0f} ms")
        except ValueError:
            continue
    return " · ".join(parts) or None


def format_word_card(
    card: dict[str, Any],
    text: str,
    server_timing: str | None = None,
    round_trip_ms: float | None = None,
) -> str:
    """The word card as lines: the tapped chunk in its sentence, then each unit with its
    Here (or why it has none), the entry's senses numbered with Here marked, any other
    entries the lookup opened, and an expression's words; then where the time went."""
    text = _nfc(text)
    start, end = card["chunk"]["span"]
    lines = [
        f"Word card (schema {card.get('schema_version', '?')}): "
        f"{text[:start]}[{text[start:end]}]{text[end:]}"
    ]
    units = card.get("units") or []
    if not units:
        lines.append("  No units in this chunk.")
    for unit in units:
        lines.append("")
        lines.extend(_card_unit_lines(unit, text, "  "))
    lines.append("")
    timing = _server_timing(server_timing)
    if timing:
        lines.append(f"Server time: {timing}")
    if round_trip_ms is not None:
        lines.append(f"Round trip: {round_trip_ms:.0f} ms")
    return "\n".join(lines).rstrip()
