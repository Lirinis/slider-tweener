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
world_space_objects = []

# values of the animation curves before the last undoable change, captured by capture_undo_values()
undo_values = {}

# the number of undo steps to search for the last change of the animation curves
UNDO_SEARCH_STEPS = 30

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
    global world_space_objects

    curve_key_values = {}
    world_space_objects = []

    if mode in options.BlendingMode.world_space_modes:
        prepare_world_space(mode)
        return

    curves, plugs = get_curves()

    # get prev and next values, so we can use them to blend while dragging slider
    is_default = mode in [options.BlendingMode.default, options.BlendingMode.scale_default]
    is_curve_tangent = bool(mode == options.BlendingMode.curve)
    is_time_offset = mode in [options.BlendingMode.time_offsetter, options.BlendingMode.time_offsetter_stagger]
    is_simplify_bake = bool(mode == options.BlendingMode.simplify_bake)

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

        if mode == options.BlendingMode.connect_neighbors:
            indices = selected_keys
            if time_range[0] - time_range[1] != 0:
                indices = cmds.keyframe(str(curve_fn.absoluteName()), q=True, time=time_range, indexValue=True)
                if indices is None:
                    continue

            add_connect_keys(curve_fn, indices, mtime_range[0].asUnits(unit), key_group)
            curve_key_values[curve_fn] = key_group
            continue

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
            for group_id, grp in enumerate(get_index_groups(selected_keys)):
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

    for curve_fn, key_group in curve_key_values.items():
        add_blend_targets(curve_fn, key_group, mode)


def get_curves():
    """
    Get the animation curves to work on: the selected curves in the Graph Editor or Dope Sheet, otherwise the curves
    of the selected objects.

    :return: Tuple of curves and plugs, plugs is None when curves are selected directly
    :rtype: (list of maya.api.OpenMaya.MFnDependencyNode, list of maya.api.OpenMaya.MPlug or None)
    """
    if utils.is_graph_editor_or_dope_sheet():
        return utils.get_selected_anim_curves(), None

    nodes = utils.get_selected_objects()
    return utils.get_anim_curves_from_objects(nodes)


def add_blend_targets(curve_fn, key_group, mode):
    """
    Stores the values the keys are blended to by the blend to frame, infinity, buffer and undo modes.
    """
    unit = om.MTime.uiUnit()

    if mode == options.BlendingMode.blend_to_frame:
        frame_a, frame_b = options.load_blend_frames()
        key_group.curve_data['frame_values'] = (curve_fn.evaluate(om.MTime(frame_a, unit)),
                                                curve_fn.evaluate(om.MTime(frame_b, unit)))

    elif mode == options.BlendingMode.blend_to_infinity:
        lines = []
        for i in range(len(key_group.key_index)):
            prev_index = curve_fn.find(om.MTime(key_group.prev_time[i], unit))
            next_index = curve_fn.find(om.MTime(key_group.next_time[i], unit))
            lines.append(get_infinity_lines(curve_fn, prev_index, next_index))
        key_group.curve_data['infinity'] = lines

    elif mode == options.BlendingMode.blend_to_buffer:
        key_group.curve_data['target_values'] = get_buffer_values(curve_fn, key_group.time)

    elif mode == options.BlendingMode.blend_to_undo:
        values = undo_values.get(curve_fn.absoluteName())
        if values:
            key_group.curve_data['target_values'] = [values.get(round(time, 4)) for time in key_group.time]


def get_infinity_key(curve_fn, pre):
    """
    Get the time of the key just before the first key (pre) or just after the last key, as seen through the curve
    infinity. With cycles it is the opposite end of the curve, otherwise the neighbouring key.

    :param curve_fn: MFnAnimCurve
    :param pre: True for the pre infinity, False for the post infinity
    :return: Time in ui units or None if the curve has less than two keys
    :rtype: float or None
    """
    count = curve_fn.numKeys
    if count < 2:
        return None

    unit = om.MTime.uiUnit()
    first_gap = curve_fn.input(1).asUnits(unit) - curve_fn.input(0).asUnits(unit)
    last_gap = curve_fn.input(count - 1).asUnits(unit) - curve_fn.input(count - 2).asUnits(unit)
    cycles = [oma.MFnAnimCurve.kCycle, oma.MFnAnimCurve.kCycleRelative]

    if pre:
        gap = last_gap if curve_fn.preInfinityType in cycles else first_gap
        return curve_fn.input(0).asUnits(unit) - gap

    gap = first_gap if curve_fn.postInfinityType in cycles else last_gap
    return curve_fn.input(count - 1).asUnits(unit) + gap


def get_infinity_lines(curve_fn, prev_index, next_index):
    """
    Get the lines continuing the animation from the previous and next key, used by blend to infinity.
    The left line goes through the previous key with the slope coming into it, the right line goes through the next
    key with the slope leaving it. At the ends of the curve the slope is taken through the curve infinity.

    :return: (prev time, prev value, prev slope, next time, next value, next slope)
    :rtype: tuple of float
    """
    unit = om.MTime.uiUnit()

    def key(index):
        return curve_fn.input(index).asUnits(unit), curve_fn.value(index)

    def infinity_key(pre):
        time = get_infinity_key(curve_fn, pre)
        if time is None:
            return None
        return time, curve_fn.evaluate(om.MTime(time, unit))

    def slope(a, b):
        if a is None or b is None or a[0] == b[0]:
            return 0.0
        return (b[1] - a[1]) / (b[0] - a[0])

    prev_key = key(prev_index)
    next_key = key(next_index)
    before = key(prev_index - 1) if prev_index > 0 else infinity_key(True)
    after = key(next_index + 1) if next_index < curve_fn.numKeys - 1 else infinity_key(False)

    return prev_key + (slope(before, prev_key),) + next_key + (slope(next_key, after),)


def get_buffer_values(curve_fn, times):
    """
    Get the values of the Graph Editor buffer curve at the given times, by temporarily swapping the buffer curve.

    :return: List of values or None if the curve has no buffer curve
    :rtype: list of float or None
    """
    name = curve_fn.absoluteName()
    if not cmds.bufferCurve(name, query=True, exists=True):
        return None

    unit = om.MTime.uiUnit()
    undo_state = cmds.undoInfo(query=True, stateWithoutFlush=True)
    cmds.undoInfo(stateWithoutFlush=False)  # swapping back and forth should not end up in the undo queue
    try:
        cmds.bufferCurve(name, swap=True)
        try:
            values = [curve_fn.evaluate(om.MTime(time, unit)) for time in times]
        finally:
            cmds.bufferCurve(name, swap=True)
    finally:
        cmds.undoInfo(stateWithoutFlush=undo_state)

    return values


def capture_undo_values():
    """
    Captures the values of the animation curves before their last change, by stepping back in the undo queue until
    the curves change and then redoing everything again. Must be called outside of the tweener command.
    """
    global undo_values
    undo_values = {}

    unit = om.MTime.uiUnit()
    current_time = cmds.currentTime(query=True)
    curves, _ = get_curves()

    # times of the keys and the current frame for each curve, looked up by name as undo can recreate nodes
    times = {}
    for curve_node in curves:
        curve_fn = oma.MFnAnimCurve(curve_node.object())
        key_times = [curve_fn.input(i).asUnits(unit) for i in range(curve_fn.numKeys)]
        times[curve_fn.absoluteName()] = key_times + [current_time]

    def snapshot():
        values = {}
        for name, curve_times in times.items():
            if not cmds.objExists(name):
                continue
            sl = om.MSelectionList()
            sl.add(name)
            curve_fn = oma.MFnAnimCurve(sl.getDependNode(0))
            values[name] = [curve_fn.evaluate(om.MTime(time, unit)) for time in curve_times]
        return values

    current = snapshot()
    previous = None
    steps = 0

    try:
        while steps < UNDO_SEARCH_STEPS and not cmds.undoInfo(query=True, undoQueueEmpty=True):
            cmds.undo()
            steps += 1
            values = snapshot()
            if values != current:
                previous = values
                break
    finally:
        for _ in range(steps):
            cmds.redo()

    if snapshot() != current:
        cmds.warning('Tweener: the animation could not be fully restored after looking up the last undo step.')

    if previous:
        for name, values in previous.items():
            undo_values[name] = dict((round(time, 4), value) for time, value in zip(times[name], values))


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


def get_index_groups(indices):
    """
    Split sorted key indices into groups of consecutive indices.

    :rtype: list of list of int
    """
    groups = [[indices[0]]]
    for index in indices[1:]:
        if index - groups[-1][-1] < 2:
            groups[-1].append(index)
        else:
            groups.append([index])

    return groups


def add_connect_keys(curve_fn, indices, current_time, key_group):
    """
    Adds the keys moved by connect to neighbors, and for each of them the offsets which connect its section to the key
    on the left and to the key on the right.

    Several keys are moved as they are, each group of consecutive keys on its own. A single key, or the current frame,
    is the boundary of a section: all keys after it move along to the left key, all keys before it to the right key.

    :param indices: Key indices to connect, or None to use the current frame
    :param current_time: Current time in ui units
    """
    unit = om.MTime.uiUnit()
    count = curve_fn.numKeys

    if indices and len(indices) > 1:
        left_sections = right_sections = get_index_groups(indices)
    else:
        if indices:
            first = last = indices[0]
        else:
            # the key on the current frame, otherwise the first key after it (left) and the last key before it (right)
            times = [curve_fn.input(i).asUnits(unit) for i in range(count)]
            first = len([time for time in times if time < current_time - 1e-4])
            last = len([time for time in times if time <= current_time + 1e-4]) - 1

        left_sections = [list(range(first, count))]
        right_sections = [list(range(last + 1))]

    left_offsets = {}
    for section in left_sections:
        if section and section[0] > 0:
            offset = curve_fn.value(section[0] - 1) - curve_fn.value(section[0])
            left_offsets.update((idx, offset) for idx in section)

    right_offsets = {}
    for section in right_sections:
        if section and section[-1] < count - 1:
            offset = curve_fn.value(section[-1] + 1) - curve_fn.value(section[-1])
            right_offsets.update((idx, offset) for idx in section)

    offsets = key_group.curve_data['connect_offsets'] = []
    for idx in sorted(set(left_offsets) | set(right_offsets)):
        add_to_key_group(curve_fn, idx, max(0, idx - 1), min(count - 1, idx + 1), key_group)
        offsets.append((left_offsets.get(idx, 0.0), right_offsets.get(idx, 0.0)))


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


# channels set by the world space modes, scale is left untouched
WORLD_SPACE_ATTRIBUTES = ['translateX', 'translateY', 'translateZ', 'rotateX', 'rotateY', 'rotateZ']


def get_world_space_nodes():
    """
    Get the transforms to work on in world space: the nodes driven by the curves selected in the Graph Editor or
    Dope Sheet, otherwise the selected objects.

    :return: List of dag paths
    :rtype: list of maya.api.OpenMaya.MDagPath
    """
    objects = []
    if utils.is_graph_editor_or_dope_sheet():
        for curve_node in utils.get_selected_anim_curves():
            node = utils.get_anim_curve_target_node(curve_node)
            if node is not None and node.hasFn(om.MFn.kTransform):
                objects.append(node)
    else:
        for node in utils.get_selected_objects():
            if node.object().hasFn(om.MFn.kTransform):
                objects.append(node.object())

    dag_paths = []
    names = set()
    for node in objects:
        dag_path = om.MDagPath.getAPathTo(node)
        if dag_path.fullPathName() not in names:
            names.add(dag_path.fullPathName())
            dag_paths.append(dag_path)

    return dag_paths


def prepare_world_space(mode):
    """
    Prepares the world space transforms of the selected objects, at the frames to change and at the frames to blend to.
    Keys are added on the translate and rotate curves where missing, so the world space pose can be set.
    """
    unit = om.MTime.uiUnit()
    time_range = utils.get_time_slider_range()
    current_time = cmds.currentTime(query=True)
    graph_editor = utils.is_graph_editor_or_dope_sheet()
    frame_a, frame_b = options.load_blend_frames()

    for dag_path in get_world_space_nodes():
        name = dag_path.fullPathName()
        curves, plugs = utils.get_anim_curves_from_objects([om.MFnDependencyNode(dag_path.node())])

        curve_fns = {}
        for curve_node, plug in zip(curves, plugs):
            attr = plug.partialName(useLongNames=True)
            if attr in WORLD_SPACE_ATTRIBUTES:
                curve_fns[attr] = oma.MFnAnimCurve(curve_node.object())

        if not curve_fns:
            continue

        key_times = sorted(set(round(curve_fn.input(i).asUnits(unit), 4)
                               for curve_fn in curve_fns.values() for i in range(curve_fn.numKeys)))

        # frames to change
        if graph_editor:
            times = set()
            for curve_fn in curve_fns.values():
                selected = cmds.keyframe(curve_fn.absoluteName(), query=True, selected=True, timeChange=True)
                times.update(round(time, 4) for time in selected or [])
        elif time_range[0] - time_range[1] != 0:
            times = set(time for time in key_times if time_range[0] <= time <= time_range[1])
        else:
            times = {round(current_time, 4)}

        if not times:
            continue

        frames = get_world_space_frames(mode, name, sorted(times), key_times, curve_fns, frame_a, frame_b)

        # make sure every translate and rotate curve has a key on the frames to change
        for frame in frames:
            mtime = om.MTime(frame['time'], unit)
            for curve_fn in curve_fns.values():
                if curve_fn.find(mtime) is None:
                    curve_fn.addKey(mtime, curve_fn.evaluate(mtime), change=anim_cache)

        joint_orient = om.MMatrix()
        if dag_path.node().hasFn(om.MFn.kJoint):
            joint_orient = om.MEulerRotation([to_radians(v) for v in cmds.getAttr(name + '.jointOrient')[0]]).asMatrix()

        rotate_axis = om.MEulerRotation([to_radians(v) for v in cmds.getAttr(name + '.rotateAxis')[0]]).asMatrix()

        world_space_objects.append({'name': name,
                                    'curves': curve_fns,
                                    'rotate_order': cmds.getAttr(name + '.rotateOrder'),
                                    'rotate_axis': rotate_axis,
                                    'joint_orient': joint_orient,
                                    'transformation': om.MFnTransform(dag_path).transformation(),
                                    'frames': frames})


def get_world_space_frames(mode, name, times, key_times, curve_fns, frame_a, frame_b):
    """
    Get the current world matrix and the world matrices to blend to (neg for the left side of the slider and pos for
    the right side) for each frame to change.

    :param name: Full path name of the object
    :param times: Sorted list of frames to change
    :param key_times: Sorted list of all key times of the object
    :param curve_fns: Dictionary of the translate and rotate curves
    :rtype: list of dict
    """
    rotate_order = cmds.getAttr(name + '.rotateOrder')

    # the keys seen through the curve infinity are used as neighbours beyond the first and last key, any of the
    # translate and rotate curves will do to look up the infinity
    infinity_curve = curve_fns[sorted(curve_fns)[0]]
    all_keys = (get_virtual_key_times(infinity_curve, key_times, True) + key_times +
                get_virtual_key_times(infinity_curve, key_times, False))

    def world_matrix(time):
        return om.MMatrix(cmds.getAttr(name + '.worldMatrix', time=time))

    def key_before(time):
        before = [key for key in all_keys if key < time - 1e-4]
        return before[-1] if before else time

    def key_after(time):
        after = [key for key in all_keys if key > time + 1e-4]
        return after[0] if after else time

    def extrapolate(time, key, other_key):
        # continue the motion between the key and the other key as a screw motion through the key
        if other_key == key:
            return world_matrix(key)
        motion = world_matrix(other_key) * world_matrix(key).inverse()
        return utils.rigid_transform_power(motion, (time - key) / (other_key - key)) * world_matrix(key)

    frames = []
    for group in get_time_groups(times, key_times):
        prev_time = key_before(group[0])
        next_time = key_after(group[-1])

        for time in group:
            frame = {'time': time,
                     'current': world_matrix(time),
                     'parent_inverse': om.MMatrix(cmds.getAttr(name + '.parentInverseMatrix', time=time)),
                     'euler': om.MEulerRotation([to_radians(cmds.getAttr(name + '.' + attr, time=time))
                                                 for attr in ('rotateX', 'rotateY', 'rotateZ')], rotate_order)}

            if mode in [options.BlendingMode.tweener_world_space, options.BlendingMode.towards_world_space]:
                frame['neg'] = world_matrix(prev_time)
                frame['pos'] = world_matrix(next_time)
            elif mode == options.BlendingMode.blend_to_frame_world_space:
                frame['neg'] = world_matrix(frame_a)
                frame['pos'] = world_matrix(frame_b)
            elif mode == options.BlendingMode.blend_to_infinity_world_space:
                frame['neg'] = extrapolate(time, next_time, key_after(next_time))
                frame['pos'] = extrapolate(time, prev_time, key_before(prev_time))

            frames.append(frame)

    return frames


def get_virtual_key_times(curve_fn, key_times, pre, count=2):
    """
    Get the times of the keys beyond the first (pre) or last key as seen through the curve infinity, closest first.

    :param curve_fn: MFnAnimCurve to take the infinity type from
    :param key_times: Sorted list of key times
    :param pre: True for the keys before the first key, False for the keys after the last key
    :param count: Number of keys to return
    :rtype: list of float
    """
    if len(key_times) < 2:
        return []

    first = key_times[0]
    last = key_times[-1]
    infinity = curve_fn.preInfinityType if pre else curve_fn.postInfinityType

    if infinity in [oma.MFnAnimCurve.kCycle, oma.MFnAnimCurve.kCycleRelative]:
        period = last - first
        if pre:
            times = [time - period for time in reversed(key_times[:-1])]
        else:
            times = [time + period for time in key_times[1:]]
    elif infinity == oma.MFnAnimCurve.kOscillate:
        if pre:
            times = [2.0 * first - time for time in key_times[1:]]
        else:
            times = [2.0 * last - time for time in reversed(key_times[:-1])]
    else:
        if pre:
            gap = key_times[1] - first
            times = [first - gap * (i + 1) for i in range(count)]
        else:
            gap = last - key_times[-2]
            times = [last + gap * (i + 1) for i in range(count)]

    times = times[:count]
    return list(reversed(times)) if pre else times


def to_radians(value):
    """
    Convert an angle in the ui unit (as returned by cmds.getAttr) to radians.
    """
    return om.MAngle(value, om.MAngle.uiUnit()).asRadians()


def get_time_groups(times, key_times):
    """
    Split times into groups of consecutive keys, two times are consecutive when no key lies in between them.

    :type times: list of float
    :type key_times: list of float
    :rtype: list of list of float
    """
    groups = []
    for time in times:
        if groups and not [key for key in key_times if groups[-1][-1] + 1e-4 < key < time - 1e-4]:
            groups[-1].append(time)
        else:
            groups.append([time])

    return groups


def world_to_local(world_object, frame, translation, rotation):
    """
    Convert a world space translation and rotation into the translate and rotate channel values of an object.

    :param world_object: Dictionary created by prepare_world_space
    :param frame: Dictionary with the frame data created by get_world_space_frames
    :type translation: maya.api.OpenMaya.MVector
    :type rotation: maya.api.OpenMaya.MQuaternion
    :return: Translate values and rotate values (radians)
    :rtype: (list of float, list of float)
    """
    world = rotation.asMatrix()
    world.setElement(3, 0, translation.x)
    world.setElement(3, 1, translation.y)
    world.setElement(3, 2, translation.z)
    local = world * frame['parent_inverse']

    # local rotation = rotate axis * rotate * joint orient
    local_rotation = om.MTransformationMatrix(local).rotation(asQuaternion=True).asMatrix()
    rotate = world_object['rotate_axis'].inverse() * local_rotation * world_object['joint_orient'].inverse()
    euler = om.MTransformationMatrix(rotate).rotation().reorder(world_object['rotate_order'])
    euler.setToClosestSolution(frame['euler'])

    # remove the offset caused by pivots, so the translate channels give the wanted position
    transformation = om.MTransformationMatrix(world_object['transformation'])
    transformation.setRotation(euler)
    transformation.setTranslation(om.MVector(0.0, 0.0, 0.0), om.MSpace.kTransform)
    offset = transformation.asMatrix()

    translate = [local.getElement(3, i) - offset.getElement(3, i) for i in range(3)]
    return translate, [euler.x, euler.y, euler.z]
