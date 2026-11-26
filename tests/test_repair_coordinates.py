import copy

import pytest

from harness.holo_agent import TOOLS, HoloAgent
from harness.llm import CallLog
from harness.opus_agent import OpusAgent
from harness.repair_coordinates import pixel_tools, to_holo_coordinates


def test_pixel_translation_matches_native_opus_click_at_center():
    native = OpusAgent(None, CallLog())
    holo = HoloAgent(None, CallLog())
    args = {'element': 'target', 'x': 640, 'y': 360}
    converted = to_holo_coordinates('click', args)
    assert native.to_actions('computer', {'action': 'left_click', 'coordinate': [640, 360]}) == [holo.to_action('click', converted)]
    assert args['x'] == 640  # original teacher action remains available for audit


def test_drag_converts_both_endpoints():
    assert to_holo_coordinates('drag', {'x': 0, 'y': 0, 'to_x': 1279, 'to_y': 719}) == {
        'x': 0, 'y': 0, 'to_x': 999, 'to_y': 999}


@pytest.mark.parametrize('value', [-1, 1280, 0.5, True, '640', None])
def test_invalid_pixels_are_rejected_not_inferred_or_clamped(value):
    with pytest.raises(ValueError):
        to_holo_coordinates('click', {'x': value, 'y': 360})


def test_teacher_schema_does_not_mutate_holo_schema():
    original = copy.deepcopy(TOOLS)
    schema = pixel_tools()
    assert TOOLS == original
    click = next(t for t in schema if t['function']['name'] == 'click')
    assert click['function']['parameters']['properties']['x']['maximum'] == 1279
    assert to_holo_coordinates('type', {'text': '132'}) == {'text': '132'}
