from io import BytesIO
from xml.etree import ElementTree

from django.test import SimpleTestCase
from PIL import Image
from PIL.PngImagePlugin import PngInfo

from apps.ai_core.image_generation.storage import AI_SOURCE_TYPE, label_png

ATTRIBUTE = "{http://iptc.org/std/Iptc4xmpExt/2008-02-29/}DigitalSourceType"


def png(info=None):
    buffer = BytesIO()
    Image.new("RGB", (256, 256), (20, 120, 200)).save(buffer, "PNG", pnginfo=info)
    return buffer.getvalue()


def text_chunks(data):
    with Image.open(BytesIO(data)) as image:
        image.load()
        return dict(image.text)


class MachineReadableMarkTests(SimpleTestCase):
    def test_generated_image_names_its_source_type(self):
        chunks = text_chunks(label_png(png()))
        self.assertEqual(list(chunks), ["XML:com.adobe.xmp"])
        root = ElementTree.fromstring(chunks["XML:com.adobe.xmp"].lstrip("\ufeff"))
        values = [node.get(ATTRIBUTE) for node in root.iter() if node.get(ATTRIBUTE)]
        self.assertEqual(values, [AI_SOURCE_TYPE])
        self.assertEqual(AI_SOURCE_TYPE, "http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia")

    def test_other_metadata_of_the_provider_is_not_passed_on(self):
        info = PngInfo()
        info.add_text("prompt", "private words")
        result = label_png(png(info))
        self.assertNotIn(b"private words", result)
        self.assertIn(AI_SOURCE_TYPE.encode(), result)

    def test_mock_is_not_declared_as_model_output(self):
        self.assertEqual(text_chunks(label_png(png(), mock=True)), {})

    def test_same_input_gives_the_same_bytes(self):
        self.assertEqual(label_png(png()), label_png(png()))
