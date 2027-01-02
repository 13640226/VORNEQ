"""The service checks everything again; the forms only explain what is wrong."""
from django import forms
from django.utils.translation import gettext_lazy as _

from . import services


class TextField(forms.CharField):
    """Uses the rules of the service, so that form and service never disagree."""

    def __init__(self, *, limit, lines=False, **kwargs):
        self.limit, self.lines = limit, lines
        attrs = {"maxlength": limit, "dir": "auto"}
        widget = forms.Textarea(attrs={**attrs, "rows": 4}) if lines else forms.TextInput(attrs=attrs)
        super().__init__(widget=widget, **kwargs)

    def clean(self, value):
        value = super().clean(value)
        try:
            return services.clean_text(value, limit=self.limit, lines=self.lines, required=self.required)
        except services.Invalid as error:
            if str(error) == "characters":
                raise forms.ValidationError(_("This text contains control characters that cannot be saved.")) from None
            raise forms.ValidationError(
                _("Please use at most %(limit)s characters."), params={"limit": self.limit}) from None


class ProjectForm(forms.Form):
    title = TextField(label=_("Title"), limit=200)
    question = TextField(label=_("What do you want to find out?"), limit=2000, lines=True, required=False,
                         help_text=_("Optional. You can change it at any time."))


class ExportForm(forms.Form):
    format = forms.ChoiceField(
        label=_("Format"), widget=forms.RadioSelect, initial="markdown",
        choices=[("markdown", _("Markdown, for reading")), ("json", _("JSON, exact, for other programs"))])
    texts = forms.BooleanField(
        label=_("Include the texts of documents, notes and chats"), required=False, initial=True)


class EraseForm(forms.Form):
    confirm = forms.BooleanField(
        label=_("Yes, delete this project for good"),
        error_messages={"required": _("Please tick the box if you want to delete the project for good.")})


class CommentForm(forms.Form):
    comment = TextField(label=_("Why does this belong here?"), limit=500, required=False)
