"""Closed errors for the local symbolic composer."""
class ComposerError(ValueError):
    """Invalid or unsupported symbolic music request/result."""

class MidiError(ComposerError):
    """Invalid or unsupported generated MIDI subset."""
