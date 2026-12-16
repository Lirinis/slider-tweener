"""
tween module - the methods that does the actual work
"""
import math
import sys

import maya.api.OpenMaya as om
import maya.api.OpenMayaAnim as oma
import maya.cmds as cmds

if sys.version_info >= (3, 0):
    import mods.utils as utils
    import mods.animdata as animdata
    import mods.options as options
else:
    import utils as utils
    import animdata as animdata
    import options as options


# intervals in frames used when baking keys, the slider value t picks the closest to 1/t
BAKE_STEPS = [1, 2, 3, 4, 5, 10, 20, 50, 100]

# gap stitcher only treats the biggest jump as a gap, if every other jump is at most this fraction of it
GAP_THRESHOLD = 0.8


def maya_useNewAPI():
    pass


def interpolate(blend, mode):
    """
    Gateway for calling the function based on interpolation type.
    """

    if mode == options.BlendingMode.between:
        interpolate_between(blend)
    
    elif mode == options.BlendingMode.towards:
        interpolate_towards(blend)
    
    elif mode == options.BlendingMode.average:
        interpolate_average(blend)
    
    elif mode == options.BlendingMode.curve:
        interpolate_curve_tangent(blend)
    
    elif mode == options.BlendingMode.default:
        interpolate_default(blend)

    elif mode in options.BlendingMode.world_space_modes:
        interpolate_world_space(blend, mode)

    elif mode == options.BlendingMode.blend_to_ease:
        interpolate_blend_to_ease(blend)

    elif mode == options.BlendingMode.blend_to_frame:
        interpolate_blend_to_frame(blend)

    elif mode == options.BlendingMode.blend_to_infinity:
        interpolate_blend_to_infinity(blend)

    elif mode in [options.BlendingMode.blend_to_buffer, options.BlendingMode.blend_to_undo]:
        interpolate_blend_to_target(blend)

    elif mode == options.BlendingMode.connect_neighbors:
        interpolate_connect_neighbors(blend)

    elif mode == options.BlendingMode.ease_in_out:
        interpolate_ease_in_out(blend)

    elif mode == options.BlendingMode.gap_stitcher:
        interpolate_gap_stitcher(blend)

    elif mode == options.BlendingMode.noise_wave:
        interpolate_noise_wave(blend)

    elif mode == options.BlendingMode.pull_push:
        interpolate_pull_push(blend)

    elif mode == options.BlendingMode.simplify_bake:
        interpolate_simplify_bake(blend)

    elif mode == options.BlendingMode.smooth_rough:
        interpolate_smooth_rough(blend)

    elif mode in [options.BlendingMode.time_offsetter, options.BlendingMode.time_offsetter_stagger]:
        interpolate_time_offsetter(blend)

    elif mode in [options.BlendingMode.scale_average,
                  options.BlendingMode.scale_default,
                  options.BlendingMode.scale_frame,
                  options.BlendingMode.scale_neighbor_left,
                  options.BlendingMode.scale_neighbor_right]:
        interpolate_scale(blend, mode)


def interpolate_between(t):
    """
    Linearly interpolate between neighbouring values.
    """
    
    for curve_fn, key_group in animdata.curve_key_values.items():
        for i in range(len(key_group.key_index)):
            new_value = lerp_between(key_group.prev_value[i],
                                     key_group.next_value[i], t)
            curve_fn.setValue(key_group.key_index[i], new_value,
                              change=animdata.anim_cache)


def interpolate_towards(t):
    """
    Interpolate towards the neighbouring values, based on current value.
    """
    
    for curve_fn, key_group in animdata.curve_key_values.items():
        for i in range(len(key_group.key_index)):
            new_value = lerp_towards(key_group.prev_value[i],
                                     key_group.next_value[i], t,
                                     key_group.value[i])
            curve_fn.setValue(key_group.key_index[i], new_value,
                              change=animdata.anim_cache)


def interpolate_average(t):
    """
    Interpolate towards or away from the average value
    """
    
    for curve_fn, key_group in animdata.curve_key_values.items():
        length = len(key_group.key_index)
        is_single = length < 2
        avg_val = 0
        if not is_single:
            avg_val = sum(key_group.value) / float(length)
        for i in range(length):
            if is_single:
                avg_val = (key_group.prev_value[i] + key_group.next_value[
                    i]) * 0.5
            prev_val = key_group.value[i] * 2 - avg_val
            new_value = lerp_towards(prev_val, avg_val, t, key_group.value[i])
            curve_fn.setValue(key_group.key_index[i], new_value,
                              change=animdata.anim_cache)


def interpolate_curve_tangent(t):
    """
    Interpolate based on key tangents.
    """
    
    # pre-calculate certain repeated values
    t = (t + 1) * 0.5  # single segment
    tp0 = pow(1 - t, 3)
    tp1 = 3 * t * pow(1 - t, 2)
    tp2 = 3 * pow(t, 2) * (1 - t)
    tp3 = pow(t, 3)
    
    t1 = t * 2.0  # left segment
    t1p0 = pow(1 - t1, 3)
    t1p1 = 3 * t1 * pow(1 - t1, 2)
    t1p2 = 3 * pow(t1, 2) * (1 - t1)
    t1p3 = pow(t1, 3)
    
    t2 = t * 2.0 - 1.0  # right segment
    t2p0 = pow(1 - t2, 3)
    t2p1 = 3 * t2 * pow(1 - t2, 2)
    t2p2 = 3 * pow(t2, 2) * (1 - t2)
    t2p3 = pow(t2, 3)
    
    for curve_fn, key_group in animdata.curve_key_values.items():
        for i in range(len(key_group.key_index)):
            if key_group.has_two_segments[i]:
                if t < 0.5:
                    p = key_group.tangent_points[i][0]
                    new_value = t1p0 * p[0].y + t1p1 * p[1].y + t1p2 * p[
                        2].y + t1p3 * p[3].y
                else:
                    p = key_group.tangent_points[i][1]
                    new_value = t2p0 * p[0].y + t2p1 * p[1].y + t2p2 * p[
                        2].y + t2p3 * p[3].y
            else:
                p = key_group.tangent_points[i][0]
                new_value = tp0 * p[0].y + tp1 * p[1].y + tp2 * p[2].y + tp3 * \
                            p[3].y
            
            curve_fn.setValue(key_group.key_index[i], new_value,
                              animdata.anim_cache)


def interpolate_default(t):
    """
    Interpolate towards or away from the attributes default value.
    """
    
    for curve_fn, key_group in animdata.curve_key_values.items():
        for i in range(len(key_group.key_index)):
            if key_group.default_value is None:
                continue
            
            new_value = lerp_towards(
                key_group.value[i] * 2 - key_group.default_value,
                key_group.default_value,
                t, key_group.value[i])
            curve_fn.setValue(key_group.key_index[i], new_value,
                              change=animdata.anim_cache)


def interpolate_ease_in_out(t):
    """
    Recalculate keys in a perfect ease in (negative) or ease out (positive) between the neighbouring keys.
    The current key values are ignored.
    """

    if t == 0:
        return restore_values()

    exponent = 1.0 + 9.0 * abs(t)

    for curve_fn, key_group in animdata.curve_key_values.items():
        for i in range(len(key_group.key_index)):
            duration = key_group.next_time[i] - key_group.prev_time[i]
            u = (key_group.time[i] - key_group.prev_time[i]) / duration if duration else 0.0

            if t < 0:
                fraction = pow(u, exponent)
            else:
                fraction = 1.0 - pow(1.0 - u, exponent)

            new_value = lerp_between(key_group.prev_value[i], key_group.next_value[i], fraction)
            curve_fn.setValue(key_group.key_index[i], new_value, change=animdata.anim_cache)


def interpolate_gap_stitcher(t):
    """
    Smooth the biggest jump (the gap) between the neighbouring keys, while maintaining the animation details.
    The gap is removed and spread out over the whole section using an ease in ease out curve.
    """

    amount = abs(t)
    exponent = 1.0 + 2.0 * amount

    def ease(u):
        if u < 0.5:
            return pow(2.0, exponent - 1.0) * pow(u, exponent)
        return 1.0 - pow(2.0, exponent - 1.0) * pow(1.0 - u, exponent)

    for curve_fn, key_group in animdata.curve_key_values.items():
        for group in get_groups(key_group):
            # the gap can only be stitched when there is something to stitch in between the neighbours
            if len(group) < 2:
                continue

            first = group[0]
            prev_value = key_group.prev_value[first]
            prev_time = key_group.prev_time[first]
            next_value = key_group.next_value[first]
            next_time = key_group.next_time[first]

            values = [prev_value] + [key_group.value[i] for i in group] + [next_value]
            times = [prev_time] + [key_group.time[i] for i in group] + [next_time]

            change = next_value - prev_value
            duration = next_time - prev_time
            if change == 0 or duration == 0:
                for i in group:
                    curve_fn.setValue(key_group.key_index[i], key_group.value[i], change=animdata.anim_cache)
                continue

            deltas = [values[j + 1] - values[j] for j in range(len(values) - 1)]
            gap_index = max(range(len(deltas)), key=lambda j: abs(deltas[j]))

            # it is only a gap if the jump clearly stands out from the other jumps
            second_biggest = max([abs(d) for j, d in enumerate(deltas) if j != gap_index])
            if second_biggest > abs(deltas[gap_index]) * GAP_THRESHOLD + 1e-9:
                for i in group:
                    curve_fn.setValue(key_group.key_index[i], key_group.value[i], change=animdata.anim_cache)
                continue

            gap = math.copysign(abs(deltas[gap_index]), change) * amount

            new_value = prev_value
            for j, i in enumerate(group):
                u0 = (times[j] - prev_time) / duration
                u1 = (times[j + 1] - prev_time) / duration
                new_value += deltas[j] + gap * (ease(u1) - ease(u0))
                if j == gap_index:
                    new_value -= gap

                curve_fn.setValue(key_group.key_index[i], new_value, change=animdata.anim_cache)


def interpolate_noise_wave(t):
    """
    Create noise (negative) or a wave (positive) out of the keys. The amplitude is based on the value range of the
    keys, or the neighbouring keys if only a single key is affected.
    """

    for curve_fn, key_group in animdata.curve_key_values.items():
        count = len(key_group.key_index)
        if count == 0:
            continue

        if count > 1:
            amplitude = max(key_group.value) - min(key_group.value)
        else:
            neighbourhood = [key_group.prev_value[0], key_group.value[0], key_group.next_value[0]]
            amplitude = 2.0 * (max(neighbourhood) - min(neighbourhood))

        for i in range(count):
            if t < 0:
                offset = key_group.noise[i] * amplitude * -t
            else:
                direction = -1.0 if i % 2 == 0 else 1.0
                offset = direction * amplitude * t

            curve_fn.setValue(key_group.key_index[i], key_group.value[i] + offset, change=animdata.anim_cache)


def interpolate_pull_push(t):
    """
    Pull keys towards (negative) or push them away (positive) from the straight line between the neighbouring keys.
    """

    for curve_fn, key_group in animdata.curve_key_values.items():
        for i in range(len(key_group.key_index)):
            line_value = utils.lerp_time(key_group.prev_value[i], key_group.prev_time[i],
                                         key_group.next_value[i], key_group.next_time[i],
                                         key_group.time[i])
            new_value = lerp_pivot(line_value, key_group.value[i], t)
            curve_fn.setValue(key_group.key_index[i], new_value, change=animdata.anim_cache)


def interpolate_smooth_rough(t):
    """
    Smooth (negative) or roughen (positive) the keys based on their immediate neighbour keys.
    """

    for curve_fn, key_group in animdata.curve_key_values.items():
        for i in range(len(key_group.key_index)):
            before_value, before_time, after_value, after_time = key_group.neighbors[i]
            line_value = utils.lerp_time(before_value, before_time, after_value, after_time, key_group.time[i])
            smooth_value = (key_group.value[i] + line_value) * 0.5

            new_value = lerp_pivot(smooth_value, key_group.value[i], t)
            curve_fn.setValue(key_group.key_index[i], new_value, change=animdata.anim_cache)


def interpolate_time_offsetter(t):
    """
    Offset the timing of the animation without moving the keys. The full slider range (-1 to 1) equals 10 frames.
    With stagger the offset is spread over the objects in order of selection.
    """

    step = animdata.TIME_OFFSET_STEP
    offset_range = animdata.TIME_OFFSET_RANGE

    for curve_fn, key_group in animdata.curve_key_values.items():
        samples = key_group.curve_data.get('time_samples')
        if not samples:
            continue

        offset = t * 10.0 * key_group.curve_data.get('stagger', 1.0)

        # samples start at (time - offset range), we need the original value at (time - offset)
        position = utils.clamp((offset_range - offset) / step, 0.0, len(samples[0]) - 1.0)
        index = min(int(math.floor(position)), len(samples[0]) - 2)
        fraction = position - index

        for i in range(len(key_group.key_index)):
            new_value = lerp_between(samples[i][index], samples[i][index + 1], fraction)
            curve_fn.setValue(key_group.key_index[i], new_value, change=animdata.anim_cache)


def interpolate_scale(t, mode):
    """
    Scale keys up (positive) or down (negative) based on a pivot value: the middle of the keys value range, the
    attribute default value, the curve value at the current frame or the left or right neighbour key.
    """

    factor = 1.0 + 2.0 * t

    for curve_fn, key_group in animdata.curve_key_values.items():
        count = len(key_group.key_index)
        if count == 0:
            continue

        for i in range(count):
            if mode == options.BlendingMode.scale_average:
                if count > 1:
                    pivot = (max(key_group.value) + min(key_group.value)) * 0.5
                else:
                    pivot = (key_group.prev_value[i] + key_group.next_value[i]) * 0.5
            elif mode == options.BlendingMode.scale_default:
                pivot = key_group.default_value
            elif mode == options.BlendingMode.scale_frame:
                pivot = key_group.curve_data.get('frame_value')
            elif mode == options.BlendingMode.scale_neighbor_left:
                pivot = key_group.prev_value[i]
            else:
                pivot = key_group.next_value[i]

            if pivot is None:
                continue

            new_value = pivot + (key_group.value[i] - pivot) * factor
            curve_fn.setValue(key_group.key_index[i], new_value, change=animdata.anim_cache)


def interpolate_simplify_bake(t):
    """
    Simplify (negative) removes the keys that change the curve shape the least, while bake (positive) adds keys
    between the existing keys. The first and last key of every range are always kept.
    """

    for curve_fn, key_group in animdata.curve_key_values.items():
        for key_range in key_group.curve_data.get('ranges', []):
            interior = key_range['interior']
            target_present = set(range(len(interior)))
            target_baked = {}

            if t < 0 and interior:
                count = max(1, int(math.floor(-t * (len(interior) + 1) / 2.0)))
                target_present -= set(key_range['removal_order'][:count])
            elif t > 0:
                target_baked = get_bake_keys(key_range, t)

            # remove keys which should no longer be on the curve
            for time in key_range['baked'] - set(target_baked):
                remove_key(curve_fn, time)

            for i in key_range['present'] - target_present:
                remove_key(curve_fn, interior[i]['time'])

            # restore original keys and add baked keys
            for i in target_present - key_range['present']:
                restore_key(curve_fn, interior[i])

            for time in set(target_baked) - key_range['baked']:
                tangent_type = target_baked[time]
                curve_fn.addKey(om.MTime(time, om.MTime.uiUnit()), key_range['bake_values'][time],
                                tangent_type, tangent_type, change=animdata.anim_cache)

            key_range['present'] = target_present
            key_range['baked'] = set(target_baked)


def get_bake_keys(key_range, t):
    """
    Get the times and tangent types of the keys to bake. Keys are placed at the bake interval closest to 1/t frames,
    counting backwards from the end of each segment between original keys. With overshoot (t > 1) keys are baked on
    half frames.

    :return: Dictionary with time as key and tangent type as value
    :rtype: dict
    """

    if t > 1:
        step = 0.5
    else:
        # snap to the closest common bake interval
        step = float(min(BAKE_STEPS, key=lambda s: abs(s - 1.0 / t)))

    segment_ends = [start for start, _ in key_range['segment_starts'][1:]] + [key_range['end']]

    bake_keys = {}
    for (start, tangent_type), end in zip(key_range['segment_starts'], segment_ends):
        if tangent_type == oma.MFnAnimCurve.kTangentFixed:
            tangent_type = oma.MFnAnimCurve.kTangentAuto

        time = end - step
        while time > start + 1e-4:
            if time in key_range['bake_values']:
                bake_keys[time] = tangent_type
            time -= step

    return bake_keys


def remove_key(curve_fn, time):
    """
    Remove the key at the given time (in ui units), if it exists.
    """

    index = curve_fn.find(om.MTime(time, om.MTime.uiUnit()))
    if index is not None:
        curve_fn.remove(index, change=animdata.anim_cache)


def restore_key(curve_fn, key):
    """
    Add an original key back to the curve including its tangents.

    :param key: Dictionary with the key data stored by animdata.add_simplify_bake_range
    """

    index = curve_fn.addKey(om.MTime(key['time'], om.MTime.uiUnit()), key['value'],
                            key['in_type'], key['out_type'], change=animdata.anim_cache)

    fixed = oma.MFnAnimCurve.kTangentFixed
    if fixed not in (key['in_type'], key['out_type']):
        return

    # unlock, otherwise setting one tangent also changes the other
    curve_fn.setTangentsLocked(index, False, change=animdata.anim_cache)

    if key['in_type'] == fixed:
        curve_fn.setTangent(index, key['in_tangent'][0], key['in_tangent'][1], True, change=animdata.anim_cache)

    if key['out_type'] == fixed:
        curve_fn.setTangent(index, key['out_tangent'][0], key['out_tangent'][1], False, change=animdata.anim_cache)

    curve_fn.setTangentsLocked(index, key['tangents_locked'], change=animdata.anim_cache)


def get_groups(key_group):
    """
    Get the key group indices split into groups of consecutive keys.

    :return: List of lists with indices into the key group lists
    :rtype: list of list of int
    """

    groups = {}
    for i, group_id in enumerate(key_group.group_id):
        groups.setdefault(group_id, []).append(i)

    return [groups[group_id] for group_id in sorted(groups)]


def restore_values():
    """
    Set all keys back to their original values.
    """

    for curve_fn, key_group in animdata.curve_key_values.items():
        for i in range(len(key_group.key_index)):
            curve_fn.setValue(key_group.key_index[i], key_group.value[i], change=animdata.anim_cache)


def interpolate_blend_to_ease(t):
    """
    Gradually blend the current keys to a perfect ease in (negative) or ease out (positive) between the neighbouring
    keys. Unlike Ease In | Out the current key values are kept at 0.
    """

    exponent = 10.0 * abs(t)

    for curve_fn, key_group in animdata.curve_key_values.items():
        for i in range(len(key_group.key_index)):
            duration = key_group.next_time[i] - key_group.prev_time[i]
            u = (key_group.time[i] - key_group.prev_time[i]) / duration if duration else 0.0
            value = key_group.value[i]

            if t < 0:
                new_value = key_group.prev_value[i] + (value - key_group.prev_value[i]) * pow(u, exponent)
            else:
                new_value = key_group.next_value[i] - (key_group.next_value[i] - value) * pow(1.0 - u, exponent)

            curve_fn.setValue(key_group.key_index[i], new_value, change=animdata.anim_cache)


def interpolate_blend_to_frame(t):
    """
    Blend keys to the value at frame A (negative) or frame B (positive).
    """

    for curve_fn, key_group in animdata.curve_key_values.items():
        frame_values = key_group.curve_data.get('frame_values')
        if frame_values is None:
            continue

        target = frame_values[0] if t < 0 else frame_values[1]
        for i in range(len(key_group.key_index)):
            new_value = lerp_between(key_group.value[i], target, abs(t))
            curve_fn.setValue(key_group.key_index[i], new_value, change=animdata.anim_cache)


def interpolate_blend_to_infinity(t):
    """
    Blend keys to the continued motion of the next key (negative) or the previous key (positive), like an infinity
    of the neighbouring animation. At the ends of the curve the motion is taken through the curve infinity.
    """

    for curve_fn, key_group in animdata.curve_key_values.items():
        lines = key_group.curve_data.get('infinity')
        if lines is None:
            continue

        for i in range(len(key_group.key_index)):
            prev_time, prev_value, prev_slope, next_time, next_value, next_slope = lines[i]
            if t < 0:
                target = next_value + next_slope * (key_group.time[i] - next_time)
            else:
                target = prev_value + prev_slope * (key_group.time[i] - prev_time)

            new_value = lerp_between(key_group.value[i], target, abs(t))
            curve_fn.setValue(key_group.key_index[i], new_value, change=animdata.anim_cache)


def interpolate_blend_to_target(t):
    """
    Blend keys to target values, the buffer curve or the values before the last undo step. Positive values blend
    towards the target, negative values go further in the opposite direction.
    """

    for curve_fn, key_group in animdata.curve_key_values.items():
        targets = key_group.curve_data.get('target_values')
        if targets is None:
            continue

        for i in range(len(key_group.key_index)):
            if targets[i] is None:
                continue

            new_value = lerp_between(key_group.value[i], targets[i], t)
            curve_fn.setValue(key_group.key_index[i], new_value, change=animdata.anim_cache)


def interpolate_connect_neighbors(t):
    """
    Offset sections of keys without changing their shape, so the first key meets the key on its left (negative) or the
    last key meets the key on its right (positive).
    """

    for curve_fn, key_group in animdata.curve_key_values.items():
        for i, (left_offset, right_offset) in enumerate(key_group.curve_data['connect_offsets']):
            # keys which only move with the other side have no offset, this also restores them when crossing the center
            offset = left_offset if t < 0 else right_offset
            curve_fn.setValue(key_group.key_index[i], key_group.value[i] + offset * abs(t), change=animdata.anim_cache)


def interpolate_world_space(t, mode):
    """
    Blend the world space translation (linear) and rotation (spherical) of objects. Tweener goes from the previous
    pose (0) to the next pose (1), the other modes blend from the current pose to the pose on the left (negative)
    or right (positive) side.
    """

    unit = om.MTime.uiUnit()

    for world_object in animdata.world_space_objects:
        curves = world_object['curves']

        for frame in world_object['frames']:
            if mode in options.BlendingMode.between_modes:
                start, end, fraction = frame['neg'], frame['pos'], t
            else:
                start, end, fraction = frame['current'], frame['neg'] if t < 0 else frame['pos'], abs(t)

            start_tm = om.MTransformationMatrix(start)
            end_tm = om.MTransformationMatrix(end)
            start_translation = start_tm.translation(om.MSpace.kWorld)
            translation = start_translation + (end_tm.translation(om.MSpace.kWorld) - start_translation) * fraction
            rotation = utils.slerp(start_tm.rotation(asQuaternion=True), end_tm.rotation(asQuaternion=True), fraction)

            translate, rotate = animdata.world_to_local(world_object, frame, translation, rotation)
            values = translate + rotate

            mtime = om.MTime(frame['time'], unit)
            for attr, value in zip(animdata.WORLD_SPACE_ATTRIBUTES, values):
                curve_fn = curves.get(attr)
                if curve_fn is None:
                    continue

                index = curve_fn.find(mtime)
                if index is not None:
                    curve_fn.setValue(index, value, change=animdata.anim_cache)


def lerp_pivot(pivot, value, t):
    """
    Move value towards the pivot (negative) or push it away from the pivot (positive).
    At -1 the value equals the pivot, at 1 the distance to the pivot is tripled.

    :param float pivot: value to move towards or away from
    :param float value: current value
    :param float t: fraction value in range [-1;1] (unclamped)
    :return: new value
    :rtype: float
    """

    factor = 1.0 + t if t < 0 else 1.0 + 2.0 * t
    return pivot + (value - pivot) * factor


def lerp_between(a, b, t):
    """
    Linear interpolate between a and b in range [0;1]

    :param float a: first value
    :param float b: second value
    :param float t: fraction value, a = -1, b = 1 (unclamped)
    :return: value between a and b
    :rtype: float
    """
    
    return a + (b - a) * t


def lerp_towards(a, b, t, current):
    """
    Linear interpolate towards a or b from current in range [-1;1]

    :param float a: first value
    :param float b: second value
    :param float t: fraction value, a = -1, b = 1 (unclamped)
    :param float current: neutral value
    :return: value between a and current, or b and current
    :rtype: float
    """

    if t < 0:
        t = t + 1.0  # remap [-1;0] to [0;1]
        return lerp_between(a, current, t)
    elif t > 0:
        return lerp_between(current, b, t)
    else:
        return current


def tick_draw_special(special=True):
    """
    Makes the currently selected keyframes use the special tick color
    """
    
    # set tick color of selected keys in graph editor or dopesheet
    if utils.is_graph_editor_or_dope_sheet():
        cmds.keyframe(tds=special)
        return

    # check if any keys are selected (not allowed when setting tds on time range)
    sl_list = om.MGlobal.getActiveSelectionList()
    it = om.MItSelectionList(sl_list, om.MFn.kAnimCurve)
    
    # clear the active key selection (if needed)
    if not it.isDone():
        cmds.selectKey(clear=True)
    
    # color the keys on the time slider
    time_range = utils.get_time_slider_range()
    cmds.keyframe(tds=special, t=time_range)
    
    # restore previous selection (if needed)
    if not it.isDone():
        om.MGlobal.setActiveSelectionList(sl_list)


def tick_draw_special_custom(special):
    """
    Makes the current set of keys use the special tick color, using the Python API.
    
    Important: NOT undoable!
    
    :param special: Use the special tick color?
    :type special: bool
    """
    
    try:
        for curve_fn, key_group in animdata.curve_key_values.items():
            for i in range(len(key_group.key_index)):
                node_fn = om.MFnDependencyNode(curve_fn.object())
                if node_fn.hasAttribute('kyts'):
                    plug = node_fn.findPlug('kyts', True)
                    if plug.isArray:
                        for index in key_group.key_index:
                            array_plug = plug.elementByLogicalIndex(index)
                            array_plug.setBool(special)
    except Exception as e:
        sys.stderr.write('%s\n' % str(e))
