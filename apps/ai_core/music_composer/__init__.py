"""Independent local symbolic music engine; no hosted integration."""
from .models import ComposeSpec, Score, Track, Note
from .compose import compose
from .midi import export_midi
from .validate import validate_midi

__all__=("ComposeSpec","Score","Track","Note","compose","export_midi","validate_midi")
