"""Explicit screenshot-pixel to Holo coordinate adapter; never guesses units."""
import copy

from harness.holo_agent import TOOLS
from harness.opus_agent import SCALED

POSITION_TOOLS = {'click', 'double_click', 'right_click', 'scroll', 'drag'}


def pixel_tools():
    tools = copy.deepcopy([t for t in TOOLS if t['function']['name'] not in ('answer', 'infeasible')])
    for tool in tools:
        props = tool['function']['parameters']['properties']
        for name, size in [('x', SCALED[0]), ('y', SCALED[1]),
                           ('to_x', SCALED[0]), ('to_y', SCALED[1])]:
            if name in props:
                props[name].update(description=f'Screenshot pixel coordinate, integer 0..{size - 1}',
                                   minimum=0, maximum=size - 1)
    return tools


def to_holo_coordinates(name, args):
    result = dict(args)
    if name not in POSITION_TOOLS:
        return result
    fields = [('x', SCALED[0]), ('y', SCALED[1])]
    if name == 'drag':
        fields += [('to_x', SCALED[0]), ('to_y', SCALED[1])]
    for key, size in fields:
        value = args.get(key)
        if type(value) is not int or not 0 <= value < size:
            raise ValueError(f'{key} must be an integer screenshot pixel in 0..{size - 1}')
        result[key] = round(value * 1000 / size)
    return result
