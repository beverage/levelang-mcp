"""Sample API response data for tests."""

SAMPLE_TRANSLATION_RESPONSE = {
    "translation": "Bonjour le monde",
    "transliteration": None,
    "transcription": None,
    "metadata": {
        "source_language": "English",
        "target_language": "French",
        "source_code": "eng",
        "target_code": "fra",
        "level": "A2",
        "level_description": "elementary proficiency",
        "mood": "Casual",
        "mode": "Written",
        "provider": "gemini",
        "model": "gemini-2.5-flash-lite",
        "temperature": 0.1,
        "processing_time_ms": 800,
    },
    "session_id": "abc-123",
}

SAMPLE_TRANSLATION_WITH_TRANSLIT = {
    "translation": "\u4f60\u597d\u4e16\u754c",
    "transliteration": "n\u01d0 h\u01ceo sh\u00ec ji\u00e8",
    "transcription": None,
    "metadata": {
        "source_language": "English",
        "target_language": "Mandarin Chinese",
        "source_code": "eng",
        "target_code": "cmn",
        "level": "HSK1",
        "level_description": "basic vocabulary",
        "mood": "Casual",
        "mode": "Written",
        "provider": "gemini",
        "model": "gemini-2.5-flash-lite",
        "temperature": 0.1,
        "processing_time_ms": 950,
    },
    "session_id": None,
}

# The breakdown plan's own example (levelang-docs/plans/2026-11-30-french-sentence-breakdown.md,
# "What the breakdown is"), with one chunk respelled.
SAMPLE_BREAKDOWN_SOURCE = "I struggled to find a flat, so I went through an agency."

SAMPLE_TRANSLATION_WITH_BREAKDOWN = {
    "translation": "J'ai eu du mal à trouver un appartement, du coup je suis passé par une agence.",
    "transliteration": "zhay oo dew mahl ah troo-VAY uhn ah-par-tuh-MAHN",
    "transcription": None,
    "breakdown": {
        "units": [
            {
                "spans": [[0, 2]],
                "kind": "word",
                "lemma": "je",
                "pos": "pron",
                "role": "subject",
            },
            {
                "spans": [[2, 16]],
                "kind": "expression",
                "lemma": "avoir du mal",
                "pos": "verb",
                "tense": "indicatif.passe_compose",
                "person": "1s",
            },
            {
                "spans": [[17, 24]],
                "kind": "word",
                "lemma": "trouver",
                "pos": "verb",
                "verb_form": "infinitive",
            },
            {"spans": [[25, 27]], "kind": "word", "lemma": "un", "pos": "article"},
            {
                "spans": [[28, 39]],
                "kind": "word",
                "lemma": "appartement",
                "pos": "noun",
            },
            {
                "spans": [[41, 48]],
                "kind": "expression",
                "lemma": "du coup",
                "pos": "adv",
            },
            {
                "spans": [[49, 51]],
                "kind": "word",
                "lemma": "je",
                "pos": "pron",
                "role": "subject",
            },
            {
                "spans": [[52, 62]],
                "kind": "grammar",
                "lemma": "passer",
                "pos": "verb",
                "tense": "indicatif.passe_compose",
                "person": "1s",
            },
            {"spans": [[63, 66]], "kind": "word", "lemma": "par", "pos": "prep"},
            {"spans": [[67, 70]], "kind": "word", "lemma": "un", "pos": "article"},
            {"spans": [[71, 77]], "kind": "word", "lemma": "agence", "pos": "noun"},
        ],
        "chunks": [
            {"span": [0, 16], "units": [0, 1], "eng": [[0, 14]]},
            {"span": [17, 24], "units": [2], "eng": [[15, 19]], "tr": [20, 28]},
            {"span": [25, 39], "units": [3, 4], "eng": [[20, 26]]},
            {"span": [41, 48], "units": [5], "eng": [[28, 30]]},
            {"span": [49, 62], "units": [6, 7], "eng": [[31, 37]]},
            {"span": [63, 66], "units": [8], "eng": [[38, 45]]},
            {"span": [67, 77], "units": [9, 10], "eng": [[46, 55]]},
        ],
        "expressions": "marked",
        "alignment": "marked",
    },
    "metadata": {
        "source_language": "English",
        "target_language": "French",
        "level": "intermediate",
        "mood": "Casual",
        "mode": "Written",
        "provider": "openai",
        "model": "example-model",
        "processing_time_ms": 1500,
    },
    "session_id": None,
}

SAMPLE_LANGUAGES_RESPONSE = {
    "languages": [
        {
            "code": "fra",
            "name": "French",
            "can_be_source": False,
            "can_be_target": True,
            "supports_transliteration": False,
            "levels": [
                {
                    "code": "beginner",
                    "display_name": "Beginner",
                    "description": "Basic vocabulary",
                },
                {
                    "code": "intermediate",
                    "display_name": "Intermediate",
                    "description": "Complex structures",
                },
                {
                    "code": "advanced",
                    "display_name": "Advanced",
                    "description": "Full grammar",
                },
                {
                    "code": "fluent",
                    "display_name": "Fluent",
                    "description": "Native equivalent",
                },
            ],
            "moods": [
                {"code": "casual", "display_name": "Casual", "is_default": True},
                {"code": "polite", "display_name": "Polite", "is_default": False},
                {"code": "formal", "display_name": "Formal", "is_default": False},
            ],
            "modes": [
                {"code": "written", "display_name": "Written", "is_default": True},
                {"code": "spoken", "display_name": "Spoken", "is_default": False},
            ],
        },
        {
            "code": "cmn",
            "name": "Mandarin Chinese",
            "can_be_source": False,
            "can_be_target": True,
            "supports_transliteration": True,
            "levels": [
                {
                    "code": "beginner",
                    "display_name": "Beginner",
                    "description": "Basic vocabulary",
                },
                {
                    "code": "intermediate",
                    "display_name": "Intermediate",
                    "description": "Complex structures",
                },
            ],
            "moods": [
                {"code": "casual", "display_name": "Casual", "is_default": True},
            ],
            "modes": [],
        },
    ],
    "total_count": 2,
}

SAMPLE_SINGLE_LANGUAGE = {
    "code": "fra",
    "name": "French",
    "can_be_source": False,
    "can_be_target": True,
    "supports_transliteration": False,
    "levels": [
        {
            "code": "beginner",
            "display_name": "Beginner",
            "description": "Basic vocabulary",
        },
        {
            "code": "intermediate",
            "display_name": "Intermediate",
            "description": "Complex structures",
        },
    ],
    "moods": [
        {
            "code": "casual",
            "display_name": "Casual",
            "is_default": True,
            "description": "Everyday conversation",
        },
        {
            "code": "formal",
            "display_name": "Formal",
            "is_default": False,
            "description": "Professional contexts",
        },
    ],
    "modes": [
        {
            "code": "written",
            "display_name": "Written",
            "is_default": True,
            "description": "Standard written French as taught in textbooks",
        },
        {
            "code": "spoken",
            "display_name": "Spoken",
            "is_default": False,
            "description": "How native French speakers actually talk in everyday conversation",
        },
    ],
}
