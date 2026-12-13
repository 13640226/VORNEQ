"""MUSIC-STUDIO-02A forms. Field bounds mirror the C01 composer contract; the
service layer re-validates everything (forms are a UX layer, not the guard)."""
from django import forms
from django.utils.translation import gettext_lazy as _

from apps.ai_core.music_composer import models as cm
from apps.ai_core.music_composer.scales import KEYS

from . import services


class ProjectForm(forms.Form):
    title = forms.CharField(label=_("Title"), max_length=120, strip=True)

    def clean_title(self):
        try:
            return services.clean_title(self.cleaned_data["title"])
        except ValueError:
            raise forms.ValidationError(_("Please enter a valid title (1–120 characters).")) from None


STYLE_LABELS = {"classical": _("Classical"), "pop": _("Pop"), "ambient": _("Ambient"), "jazz": _("Jazz")}


class ComposeForm(forms.Form):
    key = forms.ChoiceField(label=_("Key"), choices=[(k, k) for k in KEYS], initial="C major")
    style = forms.ChoiceField(label=_("Style"), choices=[(s, STYLE_LABELS.get(s, s)) for s in cm.STYLES],
                              initial="classical")
    tempo_bpm = forms.IntegerField(label=_("Tempo (BPM)"), min_value=20, max_value=400, initial=100)
    bars = forms.IntegerField(label=_("Bars"), min_value=1, max_value=cm.MAX_BARS, initial=16)
    meter = forms.TypedChoiceField(label=_("Meter"), choices=[(4, "4/4"), (3, "3/4")], coerce=int, initial=4)
    seed = forms.IntegerField(label=_("Seed"), min_value=0, max_value=2**31 - 1, initial=0,
                              help_text=_("The same settings and seed always produce the same piece."))

    def spec(self):
        d = self.cleaned_data
        return cm.ComposeSpec(d["key"], d["style"], d["tempo_bpm"], d["bars"], seed=d["seed"], meter=d["meter"])
