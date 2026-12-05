"""Pure structured-input composition; not a provider or hosted route."""
from .models import Score, Key, TimeSignature, TempoEvent, validate_spec, validate_score
from .harmony import chords
from .melody import Rng, melody
from .arrangement import sections, tracks

def compose(spec):
    validate_spec(spec)
    rng=Rng(spec.seed)
    form=sections(spec.bars)
    harmony=chords(spec,form)
    lead=melody(spec,harmony,form,rng)
    score=Score(Key(spec.key),TimeSignature(spec.meter,4),spec.bars,
                (TempoEvent(0,spec.tempo_bpm),),tracks(spec,harmony,lead,rng),
                harmony,form,spec.seed,spec.style)
    return validate_score(score,for_midi=True)
