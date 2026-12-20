"""Named configuration for Update my brief."""
from dataclasses import dataclass

UPDATE_PRESET = 'lean-10'


@dataclass(frozen=True)
class UpdatePreset:
    screening_chars: int
    screening_batch: int | None
    focus_excerpt: int
    focus_min_article_chars: int
    quick_chars: int
    quick_batch: int | None
    card_chars: int
    card_articles: int
    attach_listing: str

    def effective_model(self, choice):
        return 'hydrogen_low' if choice == 'hydrogen' else choice

    def prompt_options(self, stage):
        if stage == 'screening':
            return {'screening_limit': self.screening_chars, 'slim': True, 'lean_screening': True}
        return {'quick_limit': self.quick_chars, 'compact_quick': True}


PRESETS = {
    'lean-10': UpdatePreset(
        screening_chars=1000, screening_batch=None,
        focus_excerpt=0, focus_min_article_chars=800, quick_chars=1500, quick_batch=None, card_chars=2500,
        card_articles=3, attach_listing='full',
    ),
}


def active():
    return PRESETS[UPDATE_PRESET] if UPDATE_PRESET is not None else None


def batches(values, size):
    size = size or len(values) or 1
    for start in range(0, len(values), size):
        yield values[start:start + size]
