from apps.content_studio.adapters import (
    DailyQuestionAdapter,
    DeepTalkPromptAdapter,
    PlaybookChallengeAdapter,
    PointsRewardAdapter,
    PreferenceQuestionAdapter,
    RouletteQuestionAdapter,
    SurprisePromptAdapter,
    SyncPromptAdapter,
)

_ADAPTERS = (
    RouletteQuestionAdapter(),
    PlaybookChallengeAdapter(),
    PointsRewardAdapter(),
    DailyQuestionAdapter(),
    SyncPromptAdapter(),
    PreferenceQuestionAdapter(),
    DeepTalkPromptAdapter(),
    SurprisePromptAdapter(),
)

CONTENT_TYPES = {adapter.key: adapter for adapter in _ADAPTERS}


def get_adapter(content_type: str):
    try:
        return CONTENT_TYPES[content_type]
    except KeyError as exc:
        raise KeyError(f"Unbekannter Content-Typ: {content_type}") from exc
