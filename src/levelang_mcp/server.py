"""Levelang MCP Server -- tools and resources."""

from __future__ import annotations

import asyncio
import time
import unicodedata

import httpx

from mcp.server.fastmcp import FastMCP

from .client import LevelangClient
from .config import get_settings
from .formatting import (
    format_comparison,
    format_language_detail,
    format_language_list,
    format_translation,
    format_word_card,
)


def _sanitize_text(text: str) -> str:
    """Light sanitization of input text before sending to the backend.

    Strips leading/trailing whitespace only. Does NOT collapse internal
    newlines -- multi-line input (poems, paragraphs) is legitimate and
    should be preserved. The backend is responsible for handling newlines
    safely when constructing LLM prompts and parsing responses.
    """
    return text.strip()


# Target languages with a sentence breakdown: the backend's analyzer is French.
BREAKDOWN_LANGUAGES = frozenset({"fra"})


def _breakdown_language(code: str) -> bool:
    """Whether the backend can break a translation into this language down."""
    return code.strip().lower() in BREAKDOWN_LANGUAGES


settings = get_settings()

mcp = FastMCP(
    "Levelang",
    instructions="Proficiency-calibrated translation service. Translates text at a "
    "specific proficiency level — controlling vocabulary, grammar, and register so "
    "the output is usable by someone at that level. Use the translate tool to "
    "translate, list_languages to discover available languages, levels, moods, "
    "and modes, and lookup to open the word card for a chunk of French.",
    host=settings.mcp_host,
    port=settings.mcp_port,
)

levelang = LevelangClient()


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------


@mcp.tool()
async def translate(
    text: str,
    target_language: str,
    level: str,
    source_language: str | None = None,
    mood: str = "casual",
    mode: str | None = None,
    model: str | None = None,
    breakdown: bool = True,
) -> str:
    """Translate text to a target language at a specific proficiency level.

    Unlike standard translators that always produce native-speaker complexity,
    this calibrates output to the requested proficiency level -- beginner
    translations use simple grammar, intermediate uses more complex structures,
    etc. The result is a translation the user can read, understand, and use.

    Also supports same-language transformation: pass the same target_language
    as the source (or omit source_language entirely) to rewrite text at a
    different proficiency level within one language.

    French translations come with their sentence breakdown: the sentence cut
    into chunks, the English each chunk renders, and a table of its units with
    dictionary form, part of speech, tense, and any role, trigger, or
    expletive flag.

    Args:
        text: The text to translate (any length, any source language)
        target_language: Target language code -- use list_languages to see
            available codes (e.g. fra, deu, cmn, yue, ita, jpn)
        level: Proficiency level -- proficiency levels available for the target language (e.g. beginner, intermediate, advanced, and/or fluent)
        source_language: Optional source language code. Omit to let the
            backend auto-detect (enables same-language transformation).
        mood: Tone -- tones available for the target language
        mode: Language mode (spoken/written) -- controls whether the
            translation targets written or spoken register. Use
            list_languages to see available modes per language.
        model: LLM model to use for translation (e.g. gemini-2.5-flash,
            mistral-small-2603, gpt-4.1-nano). If omitted, uses the
            system default model.
        breakdown: French only. On by default: the request asks for the
            sentence breakdown, which adds the groups and align lines to the
            prompt and turns the transliteration on. Set false to get the
            translation exactly as a reader without the breakdown does, for
            example when tuning a prompt. Ignored for other languages.

    Returns:
        The translated text with metadata about the translation.
    """
    sanitized = _sanitize_text(text)
    asked = breakdown and _breakdown_language(target_language)
    try:
        result = await levelang.translate(
            text=sanitized,
            source_language_code=source_language,
            target_language_code=target_language,
            level=level,
            mood=mood,
            mode=mode,
            model=model,
            include_groups=True if asked else None,
        )
        return format_translation(result, source_text=sanitized, breakdown_asked=asked)
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 422:
            detail = e.response.json().get("detail", "Validation error")
            return f"Invalid request: {detail}"
        elif e.response.status_code == 429:
            return "Rate limit reached. Please wait a moment and try again."
        elif e.response.status_code >= 500:
            return "Translation service is temporarily unavailable. Please try again."
        else:
            return f"Backend error (HTTP {e.response.status_code}): {e.response.text}"
    except httpx.TimeoutException:
        return "Translation request timed out. The backend may be under heavy load."
    except httpx.ConnectError:
        return "Cannot reach the Levelang backend. Check that the service is running."
    except Exception as e:
        return f"Unexpected error: {e}"


def _chunk_span(text: str, chunk: str, occurrence: int) -> tuple[int, int] | None:
    """The span of the nth occurrence of `chunk` in `text` (both NFC), or None."""
    start = -1
    for _ in range(max(occurrence, 1)):
        start = text.find(chunk, start + 1)
        if start == -1:
            return None
    return start, start + len(chunk)


@mcp.tool()
async def lookup(
    text: str,
    chunk: str | None = None,
    span: list[int] | None = None,
    occurrence: int = 1,
    english: str | None = None,
    expression: str | None = None,
    level: str = "intermediate",
    mood: str = "casual",
    mode: str = "written",
) -> str:
    """Open the word card for one tapped chunk of a French sentence, as the app will.

    The backend reads the sentence again, finds each unit's dictionary entry, and
    marks the meaning it has here: by rule (a pronoun's role, the expletive ne),
    picked by a Decisions request with its probability, or a gloss written for
    this tap when no sense fits or the unit has no entry. Prints each unit with
    its Here (or why it has none), the entry's senses numbered with Here marked,
    any other entries the lookup opened, and the time each stage took.

    Args:
        text: The French sentence or passage (up to 3,000 characters).
        chunk: The tapped chunk as it appears in the text, e.g. "avons eu du mal".
            Give chunk or span, not both.
        span: The chunk as [start, end] code points in the NFC text, end exclusive,
            as the translate tool's breakdown gives them.
        occurrence: Which occurrence of chunk to use when it appears more than once.
        english: The chunk's English, as the breakdown paired it. Only the meaning
            pick reads it, and it helps.
        expression: The expression's dictionary form when the breakdown marked the
            chunk as one (e.g. "avoir du mal"). The backend checks it again like the
            breakdown's own groups.
        level: The result's proficiency level.
        mood: The result's mood (casual, formal, ...).
        mode: The result's mode, spoken or written: the analyzer reads spoken French
            differently.

    Returns:
        The card as text, with server and round-trip times.
    """
    sentence = unicodedata.normalize("NFC", _sanitize_text(text))
    if (chunk is None) == (span is None):
        return (
            "Give the tapped chunk as either chunk (its text) or span ([start, end])."
        )
    if span is not None:
        if len(span) != 2:
            return "span must be [start, end]."
        where = (span[0], span[1])
        tapped = sentence[span[0] : span[1]]
    else:
        tapped = unicodedata.normalize("NFC", chunk or "").strip()
        found = _chunk_span(sentence, tapped, occurrence) if tapped else None
        if found is None:
            return f'"{tapped}" is not in the text (occurrence {occurrence}).'
        where = found
    group = {"text": tapped, "lemma": expression.strip()} if expression else None
    started = time.perf_counter()
    try:
        card, timing = await levelang.lookup_word(
            text=sentence,
            span=where,
            level=level,
            mood=mood,
            mode=mode,
            english=english,
            group=group,
        )
    except httpx.HTTPStatusError as e:
        status = e.response.status_code
        if status == 422:
            detail = e.response.json().get("detail", "Validation error")
            return f"Invalid request: {detail}"
        if status == 403:
            return "The word card is not included in this key's plan."
        if status == 429:
            return "Too many lookups this minute. Wait a moment and try again."
        if status == 503:
            return (
                "Couldn't load this word: the read ran past its budget, the "
                "pipelines aren't loaded, or the word store failed."
            )
        return f"Backend error (HTTP {status}): {e.response.text}"
    except httpx.TimeoutException:
        return "Lookup timed out. The backend may be under heavy load."
    except httpx.ConnectError:
        return "Cannot reach the Levelang backend. Check that the service is running."
    except Exception as e:
        return f"Unexpected error: {e}"
    round_trip = (time.perf_counter() - started) * 1000
    return format_word_card(card, sentence, timing, round_trip)


@mcp.tool()
async def list_languages() -> str:
    """List all languages supported by Levelang with their available levels and moods.

    Use this to discover valid language codes, proficiency levels, mood
    options, and mode options before calling the translate tool.

    Returns:
        Formatted list of supported languages and their configurations.
    """
    try:
        result = await levelang.get_languages()
        return format_language_list(result)
    except httpx.HTTPStatusError as e:
        if e.response.status_code >= 500:
            return "Language service is temporarily unavailable. Please try again."
        return f"Backend error (HTTP {e.response.status_code}): {e.response.text}"
    except httpx.TimeoutException:
        return "Request timed out while fetching languages."
    except httpx.ConnectError:
        return "Cannot reach the Levelang backend. Check that the service is running."
    except Exception as e:
        return f"Unexpected error: {e}"


@mcp.tool()
async def translate_compare(
    text: str,
    target_language: str,
    source_language: str | None = None,
    mood: str = "casual",
    levels: list[str] | None = None,
    mode: str | None = None,
    model: str | None = None,
) -> str:
    """Translate text at multiple proficiency levels to compare complexity differences.

    Shows how the same text is translated differently at different levels --
    useful for understanding how grammar and vocabulary constraints change
    across proficiency. Also supports same-language transformation: pass the
    same code for target_language and source_language (or omit source_language)
    to rewrite text at each level within one language.

    Args:
        text: The text to translate (any length, any source language)
        target_language: Target language code -- use list_languages to see
            available codes (e.g. fra, deu, cmn, yue, ita, jpn)
        source_language: Optional source language code. Omit to let the
            backend auto-detect (enables same-language transformation).
        mood: Tone -- tones available for the target language
        levels: Optional list of proficiency level codes to compare
            (e.g. ["beginner", "advanced"]). If omitted, compares all
            available levels. Use list_languages to see valid codes per language.
        mode: Optional language mode (spoken/written) -- controls whether the
            translation targets written or spoken register. If omitted, compares
            all available levels. Use list_languages to see valid codes per language.
        model: LLM model to use for translation (e.g. gemini-2.5-flash,
            mistral-small-2603, gpt-4.1-nano). If omitted, uses the
            system default model.

    Returns:
        The same text translated at each requested level, formatted for comparison.
    """
    sanitized = _sanitize_text(text)

    # Fetch available levels for this language
    try:
        lang_config = await levelang.get_language(target_language)
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return f"Language '{target_language}' not found. Use list_languages to see available codes."
        return f"Backend error (HTTP {e.response.status_code}): {e.response.text}"
    except httpx.ConnectError:
        return "Cannot reach the Levelang backend. Check that the service is running."
    except httpx.TimeoutException:
        return "Request timed out while fetching language details."
    except Exception as e:
        return f"Unexpected error: {e}"

    available_levels = lang_config.get("levels", [])
    if not available_levels:
        return f"No proficiency levels configured for '{target_language}'."

    available_codes = [lv.get("code", "") for lv in available_levels if lv.get("code")]

    if levels is not None:
        invalid = [lv for lv in levels if lv not in available_codes]
        if invalid:
            return (
                f"Invalid level(s): {', '.join(invalid)}. "
                f"Available levels for '{target_language}': {', '.join(available_codes)}"
            )
        level_codes = levels
    else:
        level_codes = available_codes

    # Translate at requested levels concurrently
    async def _translate_at_level(level: str) -> dict:
        try:
            result = await levelang.translate(
                text=sanitized,
                source_language_code=source_language,
                target_language_code=target_language,
                level=level,
                mood=mood,
                mode=mode,
                model=model,
            )
            return {"level": level, "ok": True, "result": result}
        except Exception as e:
            return {"level": level, "ok": False, "error": str(e)}

    results = await asyncio.gather(*[_translate_at_level(lv) for lv in level_codes])

    return format_comparison(
        text=sanitized,
        language_name=lang_config.get("name", target_language),
        mood=mood,
        results=list(results),
        mode=mode,
    )


# ---------------------------------------------------------------------------
# Resources
# ---------------------------------------------------------------------------


@mcp.resource("levelang://languages")
async def languages_resource() -> str:
    """List of all supported languages with their levels and moods."""
    try:
        result = await levelang.get_languages()
        return format_language_list(result)
    except Exception:
        return "Unable to fetch language list from the backend."


@mcp.resource("levelang://languages/{language_code}")
async def language_detail_resource(language_code: str) -> str:
    """Detailed configuration for a specific language including level descriptions."""
    try:
        result = await levelang.get_language(language_code)
        return format_language_detail(result)
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return f"Language '{language_code}' not found."
        return f"Error fetching language details: {e.response.text}"
    except Exception:
        return f"Unable to fetch details for language '{language_code}'."


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------


@mcp.prompt()
def compare_levels(language: str = "French") -> str:
    """Create a prompt for comparing how the same text is translated at different levels.

    Args:
        language: Target language name
    """
    return f"""The user will provide a sentence or short text.
Please translate it into {language} at all available levels using the
translate_compare tool. If the user specifies particular levels to compare,
pass them via the levels parameter; otherwise omit it to compare all levels.
If the user specifies a mode (spoken or written), pass it via the mode
parameter; otherwise omit it to use the language's default mode.

After all translations, provide a brief analysis of what grammatical
features change between levels and why."""
