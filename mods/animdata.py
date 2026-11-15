"""
mods.animdata
"""
from collections import namedtuple
import math
import random
import sys

import maya.api.OpenMaya as om
import maya.api.OpenMayaAnim as oma
import maya.cmds as cmds

if sys.version_info >= (3, 0):
    import mods.options as options
    import mods.utils as utils
else:
    import options as options
    import utils as utils

anim_cache = None
curve_key_values = {}

KeyGroup = namedtuple('KeyGroup', 'key_index value prev_value next_value default_value tangent_points has_two_segments '
                                  'time prev_time next_time neighbors group_id group_pos noise curve_data')

# time offsetter samples the original curve within +/- this many frames (slider at max overshoot)
TIME_OFFSET_RANGE = 20.0
TIME_OFFSET_STEP = 0.25


def maya_useNewAPI():
    pass


def prepare(mode):
    """
    Prepares the dictionary of animation curves along with values before/after required to interpolate.
    """
    global anim_cache
    global curve_key_values
    
    # get curves
    if utils.is_graph_editor_or_dope_sheet():
        curves = utils.get_selected_anim_curves()
        plugs = None
    else:
        nodes = utils.get_selected_objects()
        curves, plugs = utils.get_anim_curves_from_objects(nodes)
    
    # get prev and next values, so we can use them to blend while dragging slider
    is_default = mode in [options.BlendingMode.default, options.BlendingMode.scale_default]
    is_curve_tangent = bool(mode == options.BlendingMode.curve)
    is_time_offset = mode in [options.BlendingMode.time_offsetter, options.BlendingMode.time_offsetter_stagger]
    is_simplify_bake = bool(mode == options.BlendingMode.simplify_bake)

    curve_key_values = {}
    time_range = utils.get_time_slider_range()
    unit = om.MTime.uiUnit()
    mtime_range = (om.MTime(time_range[0], unit), om.MTime(time_range[1], unit))
    current_mtime = om.MTime(cmds.currentTime(query=True), unit)

    stagger_factors = None
    if mode == options.BlendingMode.time_offsetter_stagger:
        stagger_factors = get_stagger_factors(curves, plugs)

    for plug_idx, curve_node in enumerate(curves):
        curve_fn = oma.MFnAnimCurve(curve_node.object())

        default_val = None
        if is_default:
            if plugs:
                default_val = utils.get_attribute_default_value(plugs[plug_idx])
            else:
                default_val = utils.get_anim_curve_default_value(curve_fn)

        key_group = KeyGroup(key_index=[],
                             value=[],
                             default_value=default_val,
                             prev_value=[],
                             next_value=[],
                             tangent_points=[],
                             has_two_segments=[],
                             time=[],
                             prev_time=[],
                             next_time=[],
                             neighbors=[],
                             group_id=[],
                             group_pos=[],
                             noise=[],
                             curve_data={})

        # scale from frame uses the value of the curve at the current frame as pivot
        if mode == options.BlendingMode.scale_frame:
            key_group.curve_data['frame_value'] = curve_fn.evaluate(current_mtime)

        if stagger_factors:
            key_group.curve_data['stagger'] = stagger_factors[plug_idx]

        selected_keys = cmds.keyframe(str(curve_fn.absoluteName()), q=True, selected=True, indexValue=True)
        if time_range[0] - time_range[1] != 0:
            # time range selected on time slider
            indices = cmds.keyframe(str(curve_fn.absoluteName()), q=True, time=time_range, indexValue=True)
            if indices is None:
                continue
            
            if indices[0] == 0:
                prev_index = 0
            else:
                prev_index = indices[0] - 1
            
            num_keys = curve_fn.numKeys
            next_index = indices[-1] + 1
            if next_index >= num_keys:
                next_index = num_keys - 1
            
            for idx in indices:
                add_to_key_group(curve_fn, idx, prev_index, next_index, key_group)

            if is_curve_tangent:
                for idx in indices:
                    add_tangent_points_to_key_group(key_group, curve_fn, prev_index, next_index, idx)

            if is_simplify_bake:
                add_simplify_bake_range(curve_fn, indices, key_group)

            if is_time_offset:
                add_time_offset_samples(curve_fn, key_group)

            curve_key_values[curve_fn] = key_group
        
        elif selected_keys is not None:
            # keys selected in graph editor or dope sheet
            index_group = []
            groups = []
            
            # find groups of consecutive key indices
            index_group.append(selected_keys[0])
            for i in range(1, len(selected_keys)):
                if selected_keys[i] - selected_keys[i - 1] < 2:
                    index_group.append(selected_keys[i])
                else:
                    groups.append(index_group)
                    index_group = [selected_keys[i]]
            
            # append last iteration
            groups.append(index_group)
            
            for group_id, grp in enumerate(groups):
                prev_index = max(0, grp[0] - 1)
                next_index = min(grp[-1] + 1, curve_fn.numKeys - 1)

                for idx in grp:
                    add_to_key_group(curve_fn, idx, prev_index, next_index, key_group, group_id=group_id)

                if is_curve_tangent:
                    for idx in grp:
                        add_tangent_points_to_key_group(key_group, curve_fn, prev_index, next_index, index=idx)

                if is_simplify_bake:
                    add_simplify_bake_range(curve_fn, grp, key_group)

            if is_time_offset:
                add_time_offset_samples(curve_fn, key_group)

            curve_key_values[curve_fn] = key_group
        else:
            # no time range or keys selected
            current_index = curve_fn.find(mtime_range[0])
            closest_index = curve_fn.findClosest(mtime_range[0])
            closest_time = curve_fn.input(closest_index)
            if current_index is not None:
                prev_index = max(0, closest_index - 1)
                next_index = min(curve_fn.numKeys - 1, closest_index + 1)
                
                # key exists, so two curve tangent segments
                if is_curve_tangent:
                    add_tangent_points_to_key_group(key_group, curve_fn, prev_index, next_index, current_index)
            else:
                if (closest_time.value - mtime_range[0].value) <= 0:
                    prev_index = closest_index
                    next_index = closest_index + 1
                else:
                    prev_index = closest_index - 1
                    next_index = closest_index
                
                if prev_index < 0:
                    prev_index = 0
                
                # add new key
                value = curve_fn.evaluate(mtime_range[0])
                current_index = curve_fn.addKey(mtime_range[0], value, change=anim_cache)
                
                next_index = min(curve_fn.numKeys - 1, next_index + 1)
                
                # there isn't any key yet, so we only have one tangent segment and thus index=None
                if is_curve_tangent:
                    add_tangent_points_to_key_group(key_group, curve_fn, prev_index, next_index, index=current_index)
                
            add_to_key_group(curve_fn, current_index, prev_index, next_index, key_group)

            if is_time_offset:
                add_time_offset_samples(curve_fn, key_group)

            curve_key_values[curve_fn] = key_group


def add_to_key_group(curve_fn, index, prev_index, next_index, key_group, group_id=0):
    """
    Adds a single curve function object to the collection of keys we wish to manipulate.

    :param group_id: Id of the group of consecutive keys the key belongs to
    """
    unit = om.MTime.uiUnit()

    value = curve_fn.value(index)
    prev_val = curve_fn.value(prev_index)
    next_val = curve_fn.value(next_index)

    key_group.key_index.append(index)
    key_group.value.append(value)
    key_group.prev_value.append(prev_val)
    key_group.next_value.append(next_val)

    key_group.time.append(curve_fn.input(index).asUnits(unit))
    key_group.prev_time.append(curve_fn.input(prev_index).asUnits(unit))
    key_group.next_time.append(curve_fn.input(next_index).asUnits(unit))

    # immediate neighbour keys (selected or not), used by smooth | rough
    before = max(0, index - 1)
    after = min(curve_fn.numKeys - 1, index + 1)
    key_group.neighbors.append((curve_fn.value(before), curve_fn.input(before).asUnits(unit),
                                curve_fn.value(after), curve_fn.input(after).asUnits(unit)))

    key_group.group_pos.append(key_group.group_id.count(group_id))
    key_group.group_id.append(group_id)

    # random value per key, so noise stays the same while dragging the slider
    key_group.noise.append(random.uniform(-1.0, 1.0))


def add_simplify_bake_range(curve_fn, indices, key_group):
    """
    Stores the keys between the first and last index, so they can be removed (simplify) or keys can be added in
    between (bake) while still being able to restore the original keys when dragging the slider.

    :param curve_fn: MFnAnimCurve
    :param indices: Consecutive key indices, the first and last key are kept
    :param key_group: KeyGroup
    """
    if len(indices) < 2:
        return

    unit = om.MTime.uiUnit()
    first = indices[0]
    last = indices[-1]

    interior = []
    for idx in range(first + 1, last):
        time = curve_fn.input(idx).asUnits(unit)
        value = curve_fn.value(idx)
        prev_time = curve_fn.input(idx - 1).asUnits(unit)
        next_time = curve_fn.input(idx + 1).asUnits(unit)
        linear = utils.lerp_time(curve_fn.value(idx - 1), prev_time, curve_fn.value(idx + 1), next_time, time)

        interior.append({'time': time,
                         'value': value,
                         'in_type': curve_fn.inTangentType(idx),
                         'out_type': curve_fn.outTangentType(idx),
                         'in_tangent': curve_fn.getTangentAngleWeight(idx, True),
                         'out_tangent': curve_fn.getTangentAngleWeight(idx, False),
                         'tangents_locked': curve_fn.tangentsLocked(idx),
                         'error': abs(value - linear)})

    # baked keys use the out tangent type of the original key starting the segment
    segment_starts = [(curve_fn.input(idx).asUnits(unit), curve_fn.outTangentType(idx)) for idx in range(first, last)]

    # values of the original curve on every half frame, used when baking keys
    bake_values = {}
    half_frame = int(math.floor(curve_fn.input(first).asUnits(unit) * 2.0)) + 1
    end_time = curve_fn.input(last).asUnits(unit)
    while half_frame / 2.0 < end_time:
        bake_values[half_frame / 2.0] = curve_fn.evaluate(om.MTime(half_frame / 2.0, unit))
        half_frame += 1

    key_group.curve_data.setdefault('ranges', []).append(
        {'start': curve_fn.input(first).asUnits(unit),
         'end': end_time,
         'interior': interior,
         'removal_order': sorted(range(len(interior)), key=lambda i: interior[i]['error']),
         'segment_starts': segment_starts,
         'bake_values': bake_values,
         'present': set(range(len(interior))),  # interior keys currently on the curve
         'baked': set()})  # times of baked keys currently on the curve


def add_time_offset_samples(curve_fn, key_group):
    """
    Samples the original curve around each key, so the time offsetter can evaluate the curve as it was before any
    values were changed while dragging the slider.
    """
    unit = om.MTime.uiUnit()
    count = int(round(2.0 * TIME_OFFSET_RANGE / TIME_OFFSET_STEP)) + 1

    samples = []
    for time in key_group.time:
        start = time - TIME_OFFSET_RANGE
        samples.append([curve_fn.evaluate(om.MTime(start + i * TIME_OFFSET_STEP, unit)) for i in range(count)])

    key_group.curve_data['time_samples'] = samples


def get_stagger_factors(curves, plugs):
    """
    Get the fraction of the time offset each curve should get, spreading the offset in order of object selection.

    :param curves: List of animation curve nodes
    :param plugs: List of plugs driven by the curves or None if curves were selected directly
    :return: List of factors in the range ]0;1] matching the curves list
    :rtype: list of float
    """
    order = [node.absoluteName() for node in utils.get_selected_objects()]

    curve_nodes = []
    for idx, curve_node in enumerate(curves):
        if plugs:
            name = om.MFnDependencyNode(plugs[idx].node()).absoluteName()
        else:
            name = utils.get_anim_curve_target_node_name(curve_node)

        if name not in order:
            order.append(name)

        curve_nodes.append(name)

    used = [name for name in order if name in curve_nodes]
    return [(used.index(name) + 1) / float(len(used)) for name in curve_nodes]


def add_tangent_points_to_key_group(key_group, curve_fn, prev_index, next_index, index=None):
    """
    Adds one or two tangent bezier point sets depending on whether index is None.
    
    If index is None, one set will be added between prev and next index.
    Otherwise two sets will be added; one between prev and current and one between current and next.
    
    :param key_group: KeyGroup
    :param curve_fn: MFnAnimCurve
    :param prev_index: Key index for the animation curve function
    :param next_index: Key index for the animation curve function
    :param index: Key index for the animation curve function
    """
    if index is None:
        key_group.has_two_segments.append(False)
        # comma to indicate tuple (my_value,)
        bezier_set = (utils.get_curve_tangents_bezier_points(curve_fn, prev_index, next_index),)
    else:
        key_group.has_two_segments.append(True)
        bezier_set = (utils.get_curve_tangents_bezier_points(curve_fn, prev_index, index),
                      utils.get_curve_tangents_bezier_points(curve_fn, index, next_index))
    
    key_group.tangent_points.append(bezier_set)
