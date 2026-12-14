"""Reads one known box on the NPU, for many boxes of a tree in a row, with the model of `ocr.py`
compiled per width bucket and kept on disk.

An ordinary box takes 2.1 ms here against 6 on the CPU; one fixed width of 320 read `Rally Points`
as `al is`, and int8 cost three errors over 35 boxes for almost no time (29 July 2026).
"""
import os
import pathlib

import numpy
import openvino
from numpy.typing import NDArray
from PIL import Image

HEIGHT = 48
BOX = 320  # the width runs in multiples of this

_HERE = os.path.dirname(os.path.abspath(__file__))
_OWN = os.path.join(_HERE, 'ocr_models')
_IR = os.path.join(_OWN, 'v6_tiny_rec.xml')
_CHARS = os.path.join(_OWN, 'v6_tiny_rec_chars.txt')
_CACHE = os.path.join(_OWN, 'ov_cache')

_core: openvino.Core | None = None
# OpenVINO ships no types, so to mypy these requests are unknown; the class is named for the reader.
_requests: dict[int, openvino.InferRequest] = {}
_list: list[str] = []


def _source_model() -> str:
    """The onnx file that rapidocr fetched itself."""
    import rapidocr
    path = os.path.join(os.path.dirname(rapidocr.__file__), 'models', 'PP-OCRv6_rec_tiny.onnx')
    if not os.path.exists(path):
        raise FileNotFoundError(
            'PP-OCRv6_rec_tiny.onnx is not there yet. Run python -m tools.ocr once; '
            'rapidocr fetches its models the first time it reads.')
    return path


def _decode() -> None:
    """One-off: convert the onnx and pull out the character list.

    The width stays free here; it is only fixed at compile time, because every width bucket has its
    own compiled model.
    """
    import onnx
    source = _source_model()
    chars = None
    for attribute in onnx.load(source).metadata_props:
        if attribute.key == 'character':
            chars = attribute.value
    if chars is None:
        raise ValueError(f'no character list in the metadata of {source}')
    with open(_CHARS, 'w', encoding='utf-8') as file:
        file.write(chars)
    openvino.save_model(openvino.convert_model(source), _IR)


def _charset(output_width: int) -> list[str]:
    """The list must be exactly as long as the model has channels, or everything shifts."""
    raw = pathlib.Path(_CHARS).read_text(encoding='utf-8').split('\n')
    for candidate in (raw, ['blank'] + raw, ['blank'] + raw + [' ']):
        if len(candidate) == output_width:
            return candidate
    raise ValueError(f'character list of {len(raw)} does not fit {int(output_width)} model channels')


def _request_for(width: int) -> openvino.InferRequest:
    """The compiled model for this width bucket; compiling happens once per bucket."""
    global _list
    assert _core is not None, 'warm_up() compiles the first model and sets the core'
    if width not in _requests:
        model = _core.read_model(_IR)
        model.reshape({model.inputs[0]: openvino.PartialShape([1, 3, HEIGHT, width])})
        compiled = _core.compile_model(model, 'NPU')
        _requests[width] = compiled.create_infer_request()
        _list = _charset(compiled.output(0).shape[-1])
    return _requests[width]


def warm_up() -> None:
    """Compiling costs a few seconds; after that it sits in the model cache."""
    global _core, _requests
    if not (os.path.exists(_IR) and os.path.exists(_CHARS)):
        _decode()
    _core = openvino.Core()
    os.makedirs(_CACHE, exist_ok=True)
    _core.set_property({'CACHE_DIR': _CACHE})
    _requests = {}
    _request_for(BOX)


def _preprocess(cut: Image.Image, width: int) -> NDArray[numpy.float32]:
    """The way PaddleOCR does it: scale to height 48, then pad after normalising.

    Padding before normalising makes the padding black instead of neutral, and then it reads
    nonsense - that cost 11 of 13 boxes before anyone noticed.
    """
    scale = HEIGHT / cut.height
    box_width = max(1, min(width, int(numpy.ceil(cut.width * scale))))
    arr = numpy.asarray(cut.resize((box_width, HEIGHT), Image.Resampling.BILINEAR), dtype=numpy.float32) / 255.0
    arr = ((arr - 0.5) / 0.5).transpose(2, 0, 1)
    canvas = numpy.zeros((3, HEIGHT, width), dtype=numpy.float32)
    canvas[:, :, :box_width] = arr
    return canvas[None]


def read_box_conf(screenshot: Image.Image, x: int, y: int, width: int, height: int) -> tuple[str, float]:
    """Returns (text, confidence) of one box.

    The confidence is the mean of the highest probability per accepted character. It comes free
    from the same output and separates "hard to read" from "this is really there": a box that
    yields the pixels of another window reads itself wrong with high confidence, while a hard box
    comes out below 0.7. Use it as a filter, not as truth.

    No margin around the box, and that is measured, 29 July 2026, over 40 boxes that the screen
    reader confirmed independently: 36 correct at margin 0, 34 at 2, 4 and 6, 27 at 8, 21 at 10. A
    margin pulls in the neighbouring character - at margin 6 a `6` was read as `16`. The widget
    rectangle is the text frame; nothing needs to be added.
    """
    if _core is None:
        warm_up()
    cut = screenshot.convert('RGB').crop((max(0, x), max(0, y), x + width, y + height))
    scaled = cut.width * HEIGHT / cut.height
    box = BOX * int(numpy.ceil(scaled / BOX))
    output = next(iter(_request_for(box).infer([_preprocess(cut, box)]).values()))
    best = output[0].argmax(axis=-1)
    scores = output[0].max(axis=-1)
    text: list[str] = []
    confidences: list[float] = []
    previous = -1
    for i, score in zip(best, scores, strict=True):
        if i != previous and i != 0:
            text.append(_list[i])
            confidences.append(float(score))
        previous = i
    confidence = sum(confidences) / len(confidences) if confidences else 0.0
    return ''.join(text).strip(), confidence
