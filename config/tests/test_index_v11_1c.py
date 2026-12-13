"""Scoped design contract; browser qualification is a separate stage."""
import re
from pathlib import Path
from django.conf import settings
from django.test import SimpleTestCase
from config.tests.test_design_tokens_contrast import THEMES, effective_tokens, contrast, _rgba

CSS = (Path(settings.BASE_DIR)/"assets/css/index-workspace-v10.css").read_text(encoding="utf-8")
PREMIUM = CSS.split("/* V11.1C:",1)[1]

class PremiumDesignContractTests(SimpleTestCase):
    def test_scoped_tokens_and_no_external_assets(self):
        for token in ("space-1","space-8","radius-lg","elev-1","elev-2","dur-fast","dur-base","ease","focus","target"):
            self.assertIn("--v11-"+token+":",PREMIUM)
        for forbidden in (":root","@import","@font-face","url(","!important; display: none"):
            self.assertNotIn(forbidden,PREMIUM)
        css=re.sub(r"/\*.*?\*/","", "/* V11.1C:"+PREMIUM, flags=re.S)
        for selector in re.findall(r"([^{}]+)\{",css):
            selector=selector.strip()
            if selector.startswith("@"):
                continue
            for item in re.sub(r":where\([^)]*\)", ":where()", selector).split(","):
                self.assertIn(".vq-ix11-home",item,selector)
    def test_mobile_first_and_content_width_breakpoint(self):
        self.assertIn("container-type: inline-size",PREMIUM)
        self.assertIn("grid-template-columns: minmax(0,1fr)",PREMIUM)
        self.assertIn("@container (min-width: 780px)",PREMIUM)
        self.assertIn("repeat(3,minmax(0,1fr))",PREMIUM)
        self.assertNotRegex(PREMIUM,r"\b(?:margin|padding|border)-(?:left|right)\b")
    def test_focus_motion_and_high_contrast(self):
        for rule in (":focus-visible",":focus-within","outline: 2px solid var(--v11-focus)",
                     "prefers-reduced-motion: reduce","transition: none !important",
                     "forced-colors: active","CanvasText","Highlight"):
            self.assertIn(rule,PREMIUM)
        self.assertIn("--v11-target: max(44px, var(--vq-target))",PREMIUM)
    def test_foundation_is_noninteractive_presentation(self):
        self.assertIn("[data-vq-music-foundation]",PREMIUM)
        self.assertNotIn("pointer-events",PREMIUM)
        self.assertIn("border-inline-start: 3px solid var(--color-editorial)",PREMIUM)
    def test_palette_contrast_for_exact_premium_surface_pairs(self):
        for theme in THEMES:
            tokens=effective_tokens(theme)
            for fg in ("text-primary","text-secondary","text-muted","accent-text"):
                for bg in ("bg-page","bg-surface","bg-elevated"):
                    with self.subTest(theme=theme,fg=fg,bg=bg):
                        self.assertGreaterEqual(contrast(_rgba(tokens["color-"+fg]),_rgba(tokens["color-"+bg])),4.5)
            self.assertGreaterEqual(contrast(_rgba(tokens["color-text-on-accent"]),_rgba(tokens["color-accent"])),4.5)

    def test_disabled_search_hover_cannot_apply_active_background(self):
        self.assertIn(".vq-ix10-send:not(:disabled):hover", CSS)
        self.assertNotIn(".vq-ix10-send:hover", CSS)
