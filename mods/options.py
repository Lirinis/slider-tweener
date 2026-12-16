"""
options module

Takes care of saving and loading preferences in Maya.
"""
import maya.cmds as cmds


class BlendingMode:
    """
    Static class, which contains the different blending modes.
    """
    
    def __init__(self):
        pass
    
    class Mode:
        def __init__(self, name, idx, tooltip):
            self.name = name
            self.idx = idx
            self.tooltip = tooltip
    
    between = Mode('Tweener', 0, 'Mode: Tweener')
    towards = Mode('Blend to Neighbors', 1, 'Mode: Blend to Neighbors')
    average = Mode('Average', 2, 'Mode: Average')
    curve = Mode('Curve', 3, 'Mode: Curve Tangent')
    default = Mode('Blend to Default', 4, 'Mode: Blend to Default')
    ease_in_out = Mode('Ease In | Out', 5, 'Mode: Ease In | Out')
    gap_stitcher = Mode('Gap Stitcher', 6, 'Mode: Gap Stitcher')
    noise_wave = Mode('Noise | Wave', 7, 'Mode: Noise | Wave')
    pull_push = Mode('Pull | Push', 8, 'Mode: Pull | Push')
    simplify_bake = Mode('Simplify | Bake Keys', 9, 'Mode: Simplify | Bake Keys')
    smooth_rough = Mode('Smooth | Rough', 10, 'Mode: Smooth | Rough')
    time_offsetter = Mode('Time Offsetter', 11, 'Mode: Time Offsetter')
    time_offsetter_stagger = Mode('Time Offsetter Stagger', 12, 'Mode: Time Offsetter Stagger')
    scale_average = Mode('Scale From Average', 13, 'Mode: Scale From Average')
    scale_default = Mode('Scale From Default', 14, 'Mode: Scale From Default')
    scale_frame = Mode('Scale From Frame', 15, 'Mode: Scale From Frame (current frame)')
    scale_neighbor_left = Mode('Scale From Neighbor Left', 16, 'Mode: Scale From Neighbor Left')
    scale_neighbor_right = Mode('Scale From Neighbor Right', 17, 'Mode: Scale From Neighbor Right')
    tweener_world_space = Mode('Tweener World Space', 18, 'Mode: Tweener World Space')
    blend_to_buffer = Mode('Blend to Buffer', 19, 'Mode: Blend to Buffer (Graph Editor buffer curves)')
    blend_to_ease = Mode('Blend to Ease', 20, 'Mode: Blend to Ease')
    blend_to_frame = Mode('Blend to Frame', 21, 'Mode: Blend to Frame (frame A on the left, frame B on the right)')
    blend_to_frame_world_space = Mode('Blend to Frame World Space', 22,
                                      'Mode: Blend to Frame World Space (frame A on the left, frame B on the right)')
    towards_world_space = Mode('Blend to Neighbors World Space', 23, 'Mode: Blend to Neighbors World Space')
    blend_to_infinity = Mode('Blend to Infinity', 24, 'Mode: Blend to Infinity')
    blend_to_infinity_world_space = Mode('Blend to Infinity World Space', 25, 'Mode: Blend to Infinity World Space')
    blend_to_undo = Mode('Blend to Undo', 26, 'Mode: Blend to Undo (the last animation change)')
    connect_neighbors = Mode('Connect to Neighbors', 27,
                             'Mode: Connect to Neighbors (moves the keys as a whole to the left or right key)')

    # convenience list, also the order of the mode combo box
    modes = [between, tweener_world_space, towards, towards_world_space, average, curve, default,
             blend_to_buffer, blend_to_ease, blend_to_frame, blend_to_frame_world_space,
             blend_to_infinity, blend_to_infinity_world_space, blend_to_undo,
             connect_neighbors, ease_in_out, gap_stitcher, noise_wave, pull_push, simplify_bake, smooth_rough,
             time_offsetter, time_offsetter_stagger,
             scale_average, scale_default, scale_frame, scale_neighbor_left, scale_neighbor_right]

    # modes which have a button on the toolbar, the rest are only available from the mode combo box
    button_modes = [between, towards, average, curve, default]

    # modes where the slider goes from 0 to 1 (one neighbour to the other), all other modes go from -1 to 1
    between_modes = [between, tweener_world_space]

    # modes which blend the world space transform of objects instead of single animation curves
    world_space_modes = [tweener_world_space, blend_to_frame_world_space, towards_world_space,
                         blend_to_infinity_world_space]

    # modes which blend to frame A (left) and frame B (right)
    frame_modes = [blend_to_frame, blend_to_frame_world_space]
    
    @staticmethod
    def get_mode_from_id(idx=0):
        for m in BlendingMode.modes:
            if m.idx == idx:
                return m
        
        return BlendingMode.between


def save_interpolation_mode(idx=0):
    """
    Saves the blending mode using Maya option variables.
    :param idx: The blending mode idx
    :type idx: int
    """
    cmds.optionVar(iv=('tweener_interp_type_id', idx))


def load_interpolation_mode():
    """
    Loads the blending mode using Maya option variables.
    :return: The loaded blending mode.
    :rtype: BlendingMode.Mode
    """
    if cmds.optionVar(exists='tweener_interp_type_id'):
        idx = int(cmds.optionVar(q='tweener_interp_type_id'))
    else:
        idx = 0
    
    for m in BlendingMode.modes:
        if idx == m.idx:
            return m
    
    return BlendingMode.between


def save_blend_frames(frame_a, frame_b):
    """
    Saves the frames used by the Blend to Frame modes.
    :param frame_a: Frame to blend to on the left side of the slider
    :param frame_b: Frame to blend to on the right side of the slider
    """
    cmds.optionVar(fv=('tweener_blend_frame_a', frame_a))
    cmds.optionVar(fv=('tweener_blend_frame_b', frame_b))


def load_blend_frames():
    """
    Loads the frames used by the Blend to Frame modes, defaults to the playback range.
    :return: Frame A and frame B
    :rtype: (float, float)
    """
    frame_a = cmds.playbackOptions(query=True, minTime=True)
    frame_b = cmds.playbackOptions(query=True, maxTime=True)

    if cmds.optionVar(exists='tweener_blend_frame_a'):
        frame_a = cmds.optionVar(q='tweener_blend_frame_a')

    if cmds.optionVar(exists='tweener_blend_frame_b'):
        frame_b = cmds.optionVar(q='tweener_blend_frame_b')

    return frame_a, frame_b


def save_overshoot(value=False):
    """
    Saves the overshoot state using Maya optionVars.
    :param value: Current state of the overshoot toggle
    """
    cmds.optionVar(iv=('tweener_overshoot', int(value)))


def load_overshoot():
    """
    Loads the overshoot state from Maya optionVars.
    :return: The loaded toggle state
    :rtype: bool
    """
    if cmds.optionVar(exists='tweener_overshoot'):
        return bool(cmds.optionVar(q='tweener_overshoot'))
    
    return False


def save_live_preview(value=True):
    """
    Saves the live preview state using Maya optionVars.
    :param value: Current state of the live preview toggle
    :return:
    """
    cmds.optionVar(iv=('tweener_live_preview', int(value)))


def load_live_preview():
    """
    Loads the live preview state from Maya optionVars.
    :return:  The loaded live preview state
    :rtype: bool
    """
    if cmds.optionVar(exists='tweener_live_preview'):
        return bool(cmds.optionVar(q='tweener_live_preview'))
    
    return True


def save_toolbar(visible=True):
    """
    Saves the visibility of window buttons
    :param visible: Whether the toolbar is visible
    """
    cmds.optionVar(iv=('tweener_toolbar', int(visible)))


def load_toolbar():
    """
    Loads the visibility of the toolbar
    :rtype: bool
    """
    if cmds.optionVar(exists='tweener_toolbar'):
        return bool(cmds.optionVar(q='tweener_toolbar'))
    
    return True  # default


def save_presets(visible=True):
    """
    Saves the visibility of the preset buttons
    :param visible: Whether the preset buttons are visible
    """
    cmds.optionVar(iv=('tweener_presets', int(visible)))


def load_presets():
    """
    Loads the visibility of the preset buttons
    :rtype: bool
    """
    if cmds.optionVar(exists='tweener_presets'):
        return bool(cmds.optionVar(q='tweener_presets'))
    
    return True  # default


def save_tick_draw_special(visible=True):
    """
    Saves the visibility of the preset buttons
    :param visible: Whether the preset buttons are visible
    """
    cmds.optionVar(iv=('tweener_tick_draw_special', int(visible)))


def load_tick_draw_special():
    """
    Loads the visibility of the preset buttons
    :rtype: bool
    """
    if cmds.optionVar(exists='tweener_tick_draw_special'):
        return bool(cmds.optionVar(q='tweener_tick_draw_special'))
    
    return False  # default
