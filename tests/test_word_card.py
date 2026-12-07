"""The lookup tool: the backend client's call, the card's formatting, and the tool's chunk."""

from __future__ import annotations

import json

from unittest.mock import AsyncMock, patch

import httpx
import pytest
import respx

from levelang_mcp.client import LevelangClient
from levelang_mcp.formatting import format_word_card


BASE_URL = "http://testserver/api/v1"
TEXT = "Il vient à la fête ? Je veux ça."
MAL = "Nous avons eu du mal à trouver une place."


def entry(lemma, pos, *senses, source="wiktionary", **reading):
    return {
        "lemma": lemma,
        "pos": pos,
        "readings": [
            {
                "source": source,
                **reading,
                "senses": [{"id": i, "gloss": g, "tags": []} for i, g in senses],
            }
        ],
    }


CARD = {
    "status": "ready",
    "schema_version": 1,
    "chunk": {"span": [0, 8]},
    "units": [
        {
            "spans": [[0, 2]],
            "kind": "word",
            "lemma": "il",
            "pos": "pron",
            "entry": entry("il", "pron", ("il-he", "he"), ("il-it", "it")),
            "also": [],
            "here": {"sense": "il-he", "p": 0.951, "by": "pick"},
            "why": None,
            "negation": None,
            "words": [],
        },
        {
            "spans": [[3, 8]],
            "kind": "word",
            "lemma": "venir",
            "pos": "verb",
            "entry": entry("venir", "verb", ("v1", "to come"), ("v2", "to come from")),
            "also": [],
            "here": None,
            "why": "below_threshold",
            "negation": None,
            "words": [],
        },
    ],
}

EXPRESSION_CARD = {
    "status": "ready",
    "schema_version": 1,
    "chunk": {"span": [5, 20]},
    "units": [
        {
            "spans": [[5, 20]],
            "kind": "expression",
            "lemma": "avoir du mal",
            "pos": "verb",
            "entry": None,
            "also": [],
            "here": {"sense": None, "gloss": "to have trouble", "source": "model"},
            "why": None,
            "negation": None,
            "words": [
                {
                    "spans": [[5, 13]],
                    "kind": "grammar",
                    "lemma": "avoir",
                    "pos": "verb",
                    "entry": entry("avoir", "verb", ("a1", "to have")),
                    "also": [],
                    "here": None,
                    "why": "in_expression",
                    "negation": None,
                    "words": [],
                }
            ],
        }
    ],
}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("LEVELANG_API_KEY", raising=False)
    from levelang_mcp.config import reset_settings

    reset_settings()
    c = LevelangClient()
    yield c
    reset_settings()


class TestClient:
    @respx.mock
    async def test_the_request_and_the_server_timing(self, client: LevelangClient):
        route = respx.post(f"{BASE_URL}/words/lookup").mock(
            return_value=httpx.Response(
                200,
                json=CARD,
                headers={"Server-Timing": "read;dur=9.0, total;dur=20.0"},
            )
        )
        card, timing = await client.lookup_word(
            text=TEXT,
            span=(0, 8),
            level="intermediate",
            mood="casual",
            mode="written",
            english="he's coming",
            group={"text": "Il vient", "lemma": "venir"},
        )
        assert card["units"][0]["lemma"] == "il"
        assert timing == "read;dur=9.0, total;dur=20.0"
        sent = json.loads(route.calls[0].request.content)
        assert sent == {
            "language": "fra",
            "text": TEXT,
            "chunk": {"span": [0, 8]},
            "level": "intermediate",
            "mood": "casual",
            "mode": "written",
            "english": "he's coming",
            "group": {"text": "Il vient", "lemma": "venir"},
        }

    @respx.mock
    async def test_no_english_and_no_group_are_left_out(self, client: LevelangClient):
        route = respx.post(f"{BASE_URL}/words/lookup").mock(
            return_value=httpx.Response(200, json=CARD)
        )
        _, timing = await client.lookup_word(
            text=TEXT, span=(0, 2), level="beginner", mood="formal", mode="spoken"
        )
        sent = json.loads(route.calls[0].request.content)
        assert "english" not in sent and "group" not in sent
        assert timing is None

    @respx.mock
    async def test_an_error_status_raises(self, client: LevelangClient):
        respx.post(f"{BASE_URL}/words/lookup").mock(
            return_value=httpx.Response(503, json={"detail": "x"})
        )
        with pytest.raises(httpx.HTTPStatusError):
            await client.lookup_word(
                text=TEXT, span=(0, 2), level="beginner", mood="casual", mode="spoken"
            )


class TestFormatting:
    def test_a_pick_and_an_unsure_one(self):
        out = format_word_card(
            CARD, TEXT, "read;dur=11.6, pick;dur=240.4, total;dur=262.0", 410.2
        )
        assert "Word card (schema 1): [Il vient] à la fête ? Je veux ça." in out
        assert "[Il] il (pron)" in out
        assert "Here: il 1. he — picked, p 0.95" in out
        assert "▸ 1. he" in out
        assert "Here: none — the pick was unsure (below the threshold)" in out
        assert "Server time: read 12 ms · pick 240 ms · total 262 ms" in out
        assert "Round trip: 410 ms" in out

    def test_an_expression_with_no_entry_opens_as_its_words(self):
        out = format_word_card(EXPRESSION_CARD, MAL)
        assert "[avons eu du mal] avoir du mal (verb) · expression" in out
        assert 'Here: "to have trouble" — written for this tap, not stored' in out
        assert "      [avons eu] avoir (verb) · grammar" in out
        assert "Here: none — a word of the expression above" in out
        assert "Server time" not in out

    def test_a_rule_and_the_other_entries(self):
        card = {
            "schema_version": 1,
            "chunk": {"span": [0, 2]},
            "units": [
                {
                    "spans": [[0, 2]],
                    "kind": "word",
                    "lemma": "dit",
                    "pos": "adj",
                    "entry": entry("dire", "verb", ("d1", "to say")),
                    "also": [entry("dit", "noun", ("n1", "saying"), source="list:x")],
                    "here": {"sense": "d1", "by": "rule"},
                }
            ],
        }
        out = format_word_card(card, "dit")
        assert "Here: dire 1. to say — by rule" in out
        assert "Also opened:" in out
        assert "dit (noun) · list:x" in out

    def test_readings_genders_and_senses_kept_out_of_the_pick(self):
        livre = {
            "lemma": "livre",
            "pos": "noun",
            "readings": [
                {
                    "source": "wiktionary",
                    "gender": ["m"],
                    "senses": [{"id": "b", "gloss": "book", "tags": []}],
                },
                {
                    "source": "wiktionary",
                    "gender": ["f"],
                    "senses": [
                        {
                            "id": "p",
                            "gloss": "pound",
                            "tags": ["informal"],
                            "parent": "unit",
                        },
                        {"id": "o", "gloss": "old sense", "tags": [], "pick": False},
                    ],
                },
            ],
        }
        card = {
            "schema_version": 1,
            "chunk": {"span": [0, 5]},
            "units": [
                {
                    "spans": [[0, 5]],
                    "kind": "word",
                    "lemma": "livre",
                    "pos": "noun",
                    "entry": livre,
                    "here": {"sense": "p", "p": 0.9, "by": "pick"},
                }
            ],
        }
        out = format_word_card(card, "livre")
        assert "reading 1, masculine:" in out and "reading 2, feminine:" in out
        assert "▸ 2. [informal] (unit) pound" in out
        assert "3. old sense  (kept out of the pick)" in out


class TestTool:
    @patch("levelang_mcp.server.levelang")
    async def test_a_chunk_by_its_text(self, mock_client):
        mock_client.lookup_word = AsyncMock(return_value=(CARD, None))
        from levelang_mcp.server import lookup

        out = await lookup(TEXT, chunk="Il vient", english="he's coming")
        kwargs = mock_client.lookup_word.call_args.kwargs
        assert kwargs["span"] == (0, 8)
        assert kwargs["english"] == "he's coming" and kwargs["group"] is None
        assert kwargs["mode"] == "written"
        assert "Here: il 1. he" in out

    @patch("levelang_mcp.server.levelang")
    async def test_the_second_occurrence(self, mock_client):
        mock_client.lookup_word = AsyncMock(return_value=(CARD, None))
        from levelang_mcp.server import lookup

        await lookup("le chat et le chien", chunk="le", occurrence=2)
        assert mock_client.lookup_word.call_args.kwargs["span"] == (11, 13)

    @patch("levelang_mcp.server.levelang")
    async def test_an_expression_goes_as_the_group(self, mock_client):
        mock_client.lookup_word = AsyncMock(return_value=(EXPRESSION_CARD, None))
        from levelang_mcp.server import lookup

        await lookup(MAL, chunk="avons eu du mal", expression="avoir du mal")
        kwargs = mock_client.lookup_word.call_args.kwargs
        assert kwargs["group"] == {"text": "avons eu du mal", "lemma": "avoir du mal"}
        assert kwargs["span"] == (5, 20)

    @patch("levelang_mcp.server.levelang")
    async def test_a_chunk_by_its_span(self, mock_client):
        mock_client.lookup_word = AsyncMock(return_value=(CARD, None))
        from levelang_mcp.server import lookup

        await lookup(TEXT, span=[3, 8])
        assert mock_client.lookup_word.call_args.kwargs["span"] == (3, 8)

    @pytest.mark.parametrize(
        ("kwargs", "says"),
        [
            ({}, "either chunk"),
            ({"chunk": "Il", "span": [0, 2]}, "either chunk"),
            ({"chunk": "absent"}, "is not in the text"),
            ({"span": [1]}, "span must be"),
        ],
    )
    @patch("levelang_mcp.server.levelang")
    async def test_a_chunk_it_cannot_place(self, mock_client, kwargs, says):
        mock_client.lookup_word = AsyncMock()
        from levelang_mcp.server import lookup

        out = await lookup(TEXT, **kwargs)
        assert says in out
        mock_client.lookup_word.assert_not_called()

    @pytest.mark.parametrize(
        ("status", "says"),
        [
            (403, "not included"),
            (429, "Too many lookups"),
            (503, "Couldn't load this word"),
        ],
    )
    @patch("levelang_mcp.server.levelang")
    async def test_an_error_from_the_backend(self, mock_client, status, says):
        request = httpx.Request("POST", f"{BASE_URL}/words/lookup")
        response = httpx.Response(status, json={"detail": "x"}, request=request)
        mock_client.lookup_word = AsyncMock(
            side_effect=httpx.HTTPStatusError("x", request=request, response=response)
        )
        from levelang_mcp.server import lookup

        assert says in await lookup(TEXT, chunk="Il")
