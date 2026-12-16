"""
ui module
"""
import sys
import os

import maya.api.OpenMaya as om
import maya.api.OpenMayaUI as omui2
import maya.OpenMayaUI as omui
import maya.cmds as cmds
import maya.mel as mel

from maya.app.general.mayaMixin import MayaQWidgetDockableMixin

# Maya version specific imports
maya_version = int(cmds.about(apiVersion=True))

if maya_version >= 20250000:
    from PySide6.QtCore import *
    from PySide6.QtGui import *
    from PySide6.QtWidgets import *
    from shiboken6 import wrapInstance
else:
    from PySide2.QtCore import *
    from PySide2.QtGui import *
    from PySide2.QtWidgets import *
    from shiboken2 import wrapInstance

if sys.version_info >= (3, 0):
    import mods.animdata as animdata
    import mods.globals as g
    import mods.options as options
    import mods.tween as tween
else:
    import animdata as animdata
    import globals as g
    import options as options
    import tween as tween

tweener_window = None

# almost invisible fill for transparent widgets: windows passes clicks on fully transparent pixels to what is behind
CLICKABLE_COLOR = QColor(0, 0, 0, 1)
PANEL_COLOR = QColor(58, 58, 58)

# icon for each blending mode, keyed by BlendingMode.Mode.idx
MODE_ICONS = {
    options.BlendingMode.between.idx: 'icons/between.svg',
    options.BlendingMode.towards.idx: 'icons/towards.svg',
    options.BlendingMode.average.idx: 'icons/average.svg',
    options.BlendingMode.curve.idx: 'icons/curve.svg',
    options.BlendingMode.default.idx: 'icons/default.svg',
    options.BlendingMode.ease_in_out.idx: 'icons/ease-in-out.svg',
    options.BlendingMode.gap_stitcher.idx: 'icons/gap-stitcher.svg',
    options.BlendingMode.noise_wave.idx: 'icons/noise-wave.svg',
    options.BlendingMode.pull_push.idx: 'icons/pull-push.svg',
    options.BlendingMode.simplify_bake.idx: 'icons/simplify-bake.svg',
    options.BlendingMode.smooth_rough.idx: 'icons/smooth-rough.svg',
    options.BlendingMode.time_offsetter.idx: 'icons/time-offsetter.svg',
    options.BlendingMode.time_offsetter_stagger.idx: 'icons/time-offsetter-stagger.svg',
    options.BlendingMode.scale_average.idx: 'icons/scale-average.svg',
    options.BlendingMode.scale_default.idx: 'icons/scale-default.svg',
    options.BlendingMode.scale_frame.idx: 'icons/scale-frame.svg',
    options.BlendingMode.scale_neighbor_left.idx: 'icons/scale-neighbor-left.svg',
    options.BlendingMode.scale_neighbor_right.idx: 'icons/scale-neighbor-right.svg',
    options.BlendingMode.tweener_world_space.idx: 'icons/tweener-world-space.svg',
    options.BlendingMode.blend_to_buffer.idx: 'icons/blend-buffer.svg',
    options.BlendingMode.blend_to_ease.idx: 'icons/blend-ease.svg',
    options.BlendingMode.blend_to_frame.idx: 'icons/blend-frame.svg',
    options.BlendingMode.blend_to_frame_world_space.idx: 'icons/blend-frame-world-space.svg',
    options.BlendingMode.towards_world_space.idx: 'icons/towards-world-space.svg',
    options.BlendingMode.blend_to_infinity.idx: 'icons/blend-infinity.svg',
    options.BlendingMode.blend_to_infinity_world_space.idx: 'icons/blend-infinity-world-space.svg',
    options.BlendingMode.blend_to_undo.idx: 'icons/blend-undo.svg',
    options.BlendingMode.connect_neighbors.idx: 'icons/connect-neighbors.svg',
}


def maya_useNewAPI():
    pass


def get_main_maya_window():
    ptr = omui.MQtUtil.mainWindow()

    if sys.version_info < (3, 0):
        try:
            ptr = int(ptr)
        except NameError:
            pass

    return wrapInstance(ptr, QMainWindow)


def show(restore=False):
    TweenerUIScript(restore=restore)


def close():
    global tweener_window

    if cmds.workspaceControl('tweenerUIWindowWorkspaceControl', exists=True):
        cmds.deleteUI('tweenerUIWindowWorkspaceControl')

    tweener_window = None  # the widget is deleted together with the workspace control


def add_shelf_button(path=None):
    """
    Setup shelf button (during installation)
    """

    if not path:
        path = g.plugin_path

    if path.endswith('/'):
        path = path[:-1]

    icon_path = path + '/icons/tweener-icon.png'

    gShelfTopLevel = mel.eval('$tmpVar=$gShelfTopLevel')
    tabs = cmds.tabLayout(gShelfTopLevel, query=True, childArray=True)

    for tab in tabs:
        if cmds.shelfLayout(tab, query=True, visible=True):
            cmds.shelfButton(parent=tab, annotation='Open Tweener', label='Tweener',
                             image=icon_path,
                             useAlpha=True, style='iconOnly',
                             command="import maya.cmds as cmds\n"
                                     "if cmds.pluginInfo('tweener.py', q=True, registered=True):\n"
                                     "\tif cmds.pluginInfo('tweener.py', q=True, loaded=False):\n"
                                     "\t\tcmds.loadPlugin('tweener.py')\n"
                                     "\tcmds.tweener()\n"
                                     "else:\n"
                                     "\tcmds.warning('tweener.py is not registered')")


class TweenerUI(MayaQWidgetDockableMixin, QDialog):
    def __init__(self, parent=None):
        super(TweenerUI, self).__init__(parent=parent)

        # set slider window properties
        self.setWindowTitle('Tweener')

        if os.name == 'nt':  # windows platform
            self.setWindowFlags(Qt.Window)
        else:
            self.setWindowFlags(Qt.Window | Qt.WindowStaysOnTopHint)

        # maya's automatic window management, maybe not needed after workspace control
        # self.setProperty("saveWindowPref", True)

        # variables
        self.idle_callback = None
        self.dragging = False
        self.busy = False
        self.live_preview = True
        self.window_drag_offset = None  # set while the floating window is dragged by the mode name panel
        self.frameless_tabs = None  # maya's tab widget around the floating window, while its frame is turned off
        self.watched_control = None  # workspace control watched for being floated or docked

        # define window dimensions
        self.setMinimumWidth(apply_dpi_scaling(418))
        self.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Minimum)

        # style
        self.setStyleSheet(
            'QLineEdit { padding: 0 %spx; border-radius: %spx; }'
            'QLineEdit:disabled { color: rgb(128, 128, 128); background-color: rgb(64, 64, 64); }'
            'QLabel:disabled { background-color: none; }'
            'QPushButton { padding: 0; border-radius: %spx; background-color: rgb(93, 93, 93); }'
            'QPushButton:hover { background-color: rgb(112, 112, 112); }'
            'QPushButton:pressed { background-color: rgb(29, 29, 29); }'
            'QPushButton:checked { background-color: rgb(82, 133, 166); }' % (
                apply_dpi_scaling(3),
                apply_dpi_scaling(2),
                apply_dpi_scaling(1))
        )

        widget_height = apply_dpi_scaling(16)

        # setup central widget and layout
        main_widget = self
        main_layout = QVBoxLayout(main_widget)
        # self.setCentralWidget(main_widget)

        margin = apply_dpi_scaling(4)
        main_layout.setContentsMargins(margin, margin, margin, margin)
        main_layout.setAlignment(Qt.AlignTop)
        main_layout.setSpacing(apply_dpi_scaling(4))

        # top button layout
        self.toolbar_widget = QWidget(main_widget)
        main_layout.addWidget(self.toolbar_widget)

        toolbar_layout = QHBoxLayout(self.toolbar_widget)
        toolbar_layout.setContentsMargins(0, 0, 0, 0)

        # mode buttons
        self.interpolation_mode = options.BlendingMode.between
        mode_layout = QHBoxLayout()
        mode_layout.setSpacing(apply_dpi_scaling(2))
        mode_between_btn = ModeButton(mode=options.BlendingMode.between,
                                      icon='icons/between.svg')
        mode_towards_btn = ModeButton(mode=options.BlendingMode.towards,
                                      icon='icons/towards.svg')
        mode_average_btn = ModeButton(mode=options.BlendingMode.average,
                                      icon='icons/average.svg')
        mode_curve_tangent_btn = ModeButton(mode=options.BlendingMode.curve,
                                            icon='icons/curve.svg')
        mode_default_btn = ModeButton(mode=options.BlendingMode.default,
                                      icon='icons/default.svg')

        mode_between_btn.clicked.connect(self.set_mode_button)
        mode_between_btn.setChecked(True)
        mode_towards_btn.clicked.connect(self.set_mode_button)
        mode_average_btn.clicked.connect(self.set_mode_button)
        mode_curve_tangent_btn.clicked.connect(self.set_mode_button)
        mode_default_btn.clicked.connect(self.set_mode_button)

        mode_between_btn.setToolTip(options.BlendingMode.between.tooltip)
        mode_towards_btn.setToolTip(options.BlendingMode.towards.tooltip)
        mode_average_btn.setToolTip(options.BlendingMode.average.tooltip)
        mode_curve_tangent_btn.setToolTip(options.BlendingMode.curve.tooltip)
        mode_default_btn.setToolTip(options.BlendingMode.default.tooltip)

        self.mode_button_group = QButtonGroup()
        self.mode_button_group.addButton(mode_between_btn)
        self.mode_button_group.addButton(mode_towards_btn)
        self.mode_button_group.addButton(mode_average_btn)
        self.mode_button_group.addButton(mode_curve_tangent_btn)
        self.mode_button_group.addButton(mode_default_btn)

        self.mode_button_group.setId(mode_between_btn,
                                     options.BlendingMode.between.idx)
        self.mode_button_group.setId(mode_towards_btn,
                                     options.BlendingMode.towards.idx)
        self.mode_button_group.setId(mode_average_btn,
                                     options.BlendingMode.average.idx)
        self.mode_button_group.setId(mode_curve_tangent_btn,
                                     options.BlendingMode.curve.idx)
        self.mode_button_group.setId(mode_default_btn,
                                     options.BlendingMode.default.idx)

        mode_layout.addWidget(mode_between_btn)
        mode_layout.addWidget(mode_towards_btn)
        mode_layout.addWidget(mode_average_btn)
        mode_layout.addWidget(mode_curve_tangent_btn)
        mode_layout.addWidget(mode_default_btn)

        # misc buttons
        misc_button_layout = QHBoxLayout()
        misc_button_layout.setSpacing(apply_dpi_scaling(2))

        self.overshoot_btn = ModeButton(icon='icons/overshoot.svg')
        self.overshoot_btn.clicked.connect(self.overshoot_button_clicked)
        self.overshoot_btn.setToolTip('Toggle Overshoot')

        self.keyhammer_btn = ModeButton(icon='icons/keyhammer.svg', is_checkable=False)
        self.keyhammer_btn.clicked.connect(self.keyhammer_button_clicked)
        self.keyhammer_btn.setToolTip('Hammer Keys')

        self.tick_draw_special_btn = ModeButton(icon='icons/tick-special.svg', is_checkable=False, mini_button=True)
        self.tick_draw_special_btn.clicked.connect(self.tick_draw_special_clicked)
        self.tick_draw_special_btn.setToolTip('Set special tick color for keyframe')

        self.tick_draw_normal_btn = ModeButton(icon='icons/tick-normal.svg', is_checkable=False, mini_button=True)
        self.tick_draw_normal_btn.clicked.connect(self.tick_draw_normal_clicked)
        self.tick_draw_normal_btn.setToolTip('Set normal tick color for keyframe')

        self.live_preview_btn = ModeButton(icon='icons/live-preview.svg', is_checkable=True)
        self.live_preview_btn.clicked.connect(self.live_preview_clicked)
        self.live_preview_btn.setToolTip('Live Preview')

        misc_button_layout.addWidget(self.overshoot_btn)
        misc_button_layout.addSpacerItem(QSpacerItem(8, 1, QSizePolicy.Minimum, QSizePolicy.Minimum))
        misc_button_layout.addWidget(self.keyhammer_btn)
        misc_button_layout.addSpacerItem(QSpacerItem(8, 1, QSizePolicy.Minimum, QSizePolicy.Minimum))
        misc_button_layout.addWidget(self.tick_draw_special_btn)
        misc_button_layout.addWidget(self.tick_draw_normal_btn)
        misc_button_layout.addSpacerItem(QSpacerItem(8, 1, QSizePolicy.Minimum, QSizePolicy.Minimum))
        misc_button_layout.addWidget(self.live_preview_btn)

        # slider (preset points are drawn directly on the slider groove)
        slider_widget = self.slider_widget = QWidget(main_widget)
        main_layout.addSpacerItem(QSpacerItem(1, 8, QSizePolicy.MinimumExpanding, QSizePolicy.MinimumExpanding))
        main_layout.addWidget(slider_widget)
        slider_widget.setSizePolicy(QSizePolicy.MinimumExpanding, QSizePolicy.Minimum)

        slider_layout = QHBoxLayout(slider_widget)
        slider_layout.setContentsMargins(0, 0, 0, 0)
        slider_layout.setSpacing(apply_dpi_scaling(4))

        groove_height = apply_dpi_scaling(10)
        groove_margin = apply_dpi_scaling(4)
        handle_border = apply_dpi_scaling(1)
        handle_margin = apply_dpi_scaling(-3) - handle_border
        handle_width = groove_height - 2 * handle_margin - 2 * handle_border
        handle_border_radius = int((handle_width + handle_border * 2) / 2.0)

        self.slider = PresetSlider(groove_height=groove_height,
                                   groove_margin=groove_margin,
                                   handle_size=handle_width + 2 * handle_border)
        self.slider.setFixedHeight(widget_height + apply_dpi_scaling(3))
        self.slider.setMinimumWidth(apply_dpi_scaling(100))
        self.slider.setTickInterval(1)

        self.slider.sliderPressed.connect(self.slider_pressed)
        self.slider.valueChanged.connect(self.slider_changed)
        self.slider.sliderReleased.connect(self.slider_released)
        self.slider.presetClicked.connect(self.fraction_clicked)

        # the groove (with its preset points) is painted by PresetSlider, the stylesheet only draws the handle
        self.slider.setStyleSheet("QSlider::groove:horizontal {"
                                  "background: transparent;"
                                  "border: 0px;"
                                  "height: %spx;"
                                  "margin: 0 %spx; padding: 0;"
                                  "}"
                                  "QSlider::handle:horizontal {"
                                  "background: #BDBDBD;"
                                  "width: %spx;"  # groove height = 10, plus margin -3px * 2 === 16px
                                  "border: %spx solid #2b2b2b;"
                                  "border-radius: %spx;"
                                  "margin: %spx 0; padding: 0;"  # negative margin expands outside groove
                                  "}" % (groove_height, groove_margin,
                                         handle_width, handle_border,
                                         handle_border_radius, handle_margin))

        # frames to blend to in the blend to frame modes, A on the left side of the slider and B on the right side
        frame_a, frame_b = options.load_blend_frames()
        self.frame_a_spin = self.create_frame_spin_box(frame_a, 'Frame A: blend to this frame on the left side')
        self.frame_b_spin = self.create_frame_spin_box(frame_b, 'Frame B: blend to this frame on the right side')

        slider_layout.setAlignment(self.slider, Qt.AlignCenter)
        slider_layout.addWidget(self.frame_a_spin)
        slider_layout.addWidget(self.slider)
        slider_layout.addWidget(self.frame_b_spin)

        # panel with the name of the current mode, also shows the slider value while dragging
        self.mode_label = QLabel('')
        self.mode_label.setAlignment(Qt.AlignCenter)
        self.mode_label.setFixedHeight(apply_dpi_scaling(18))
        self.mode_label.setStyleSheet('QLabel { background-color: %s; border-radius: %spx; padding: 0 %spx; }'
                                      % (PANEL_COLOR.name(), apply_dpi_scaling(2), apply_dpi_scaling(8)))
        main_layout.addWidget(self.mode_label, 0, Qt.AlignHCenter)  # aligned, so it is only as wide as its text

        # combine layouts
        toolbar_layout.addLayout(mode_layout)
        toolbar_layout.addStretch()
        toolbar_layout.addLayout(misc_button_layout)

        # right click menu
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.show_popup)
        self.popupMenu = QMenu()

        # all blending modes in two columns at the top of the menu
        mode_menu_action = QWidgetAction(self.popupMenu)
        mode_menu_action.setDefaultWidget(self.create_mode_menu_widget())
        self.popupMenu.addAction(mode_menu_action)
        self.popupMenu.addSeparator()

        # same toggles as the overshoot and live preview toolbar buttons, synced when the menu opens
        self.overshoot_action = self.popupMenu.addAction(QIcon(g.plugin_path + '/icons/overshoot.svg'), "Overshoot")
        self.overshoot_action.setCheckable(True)
        self.overshoot_action.triggered.connect(self.popup_overshoot_clicked)

        self.live_preview_action = self.popupMenu.addAction(QIcon(g.plugin_path + '/icons/live-preview.svg'),
                                                            "Live Preview")
        self.live_preview_action.setCheckable(True)
        self.live_preview_action.triggered.connect(self.popup_live_preview_clicked)

        self.popupMenu.addSeparator()

        self.toolbar_action = self.PBSaveFileCB = self.popupMenu.addAction("Toolbar")
        self.toolbar_action.setCheckable(True)
        self.toolbar_action.triggered.connect(self.popup_toolbar_clicked)

        self.preset_action = self.PBSaveFileCB = self.popupMenu.addAction("Preset Buttons")
        self.preset_action.setCheckable(True)
        self.preset_action.triggered.connect(self.popup_presets_clicked)

        self.tick_draw_special_action = self.PBSaveFileCB = self.popupMenu.addAction("Special Key Tick Color")
        self.tick_draw_special_action.setCheckable(True)
        self.tick_draw_special_action.triggered.connect(self.popup_tick_draw_special_clicked)

        self.popupMenu.addSeparator()

        # deferred, so the window is not deleted while its menu is still running
        self.close_action = self.popupMenu.addAction("Close")
        self.close_action.triggered.connect(lambda checked=False: QTimer.singleShot(0, close))

        # zones left and right of the slider for changing the window width, only shown while floating
        self.resize_handles = [ResizeHandle(self, left=True), ResizeHandle(self, left=False)]
        for handle in self.resize_handles:
            handle.hide()
        self.slider_widget.installEventFilter(self)  # the handles follow the slider row

        self.load_preferences()
        self.set_mode(self.interpolation_mode)
        self.update_slider_range()
        self.update_preset_buttons()

    def create_mode_menu_widget(self):
        """
        Creates the grid of mode buttons shown in the right click menu, filled column by column
        """
        widget = QWidget()
        widget.setStyleSheet(
            'QPushButton { text-align: left; padding: %spx %spx; border: none; border-radius: %spx;'
            ' background-color: transparent; }'
            'QPushButton:checked { background-color: rgb(93, 93, 93); }'
            'QPushButton:hover { background-color: rgb(82, 133, 166); }' % (
                apply_dpi_scaling(2),
                apply_dpi_scaling(6),
                apply_dpi_scaling(2)))

        layout = QGridLayout(widget)
        margin = apply_dpi_scaling(4)
        layout.setContentsMargins(margin, margin, margin, margin)
        layout.setHorizontalSpacing(apply_dpi_scaling(6))
        layout.setVerticalSpacing(apply_dpi_scaling(1))

        self.mode_menu_group = QButtonGroup(widget)
        self.mode_menu_group.setExclusive(True)

        modes = options.BlendingMode.modes
        rows = (len(modes) + 1) // 2

        for i, mode in enumerate(modes):
            button = QPushButton(mode.name)
            button.setIcon(QIcon(g.plugin_path + '/' + MODE_ICONS[mode.idx]))
            button.setIconSize(QSize(apply_dpi_scaling(18), apply_dpi_scaling(18)))
            button.setCheckable(True)
            button.setToolTip(mode.tooltip)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            button.clicked.connect(lambda checked=False, m=mode: self.mode_menu_clicked(m))

            self.mode_menu_group.addButton(button, mode.idx)
            layout.addWidget(button, i % rows, i // rows)

        return widget

    def mode_menu_clicked(self, mode):
        self.popupMenu.close()
        if mode is not self.interpolation_mode:
            self.set_mode(mode)

    def showEvent(self, event):
        super(TweenerUI, self).showEvent(event)

        # watch the workspace control, it is moved to a new window when it is floated or docked
        control = self.parentWidget()
        if control is not None and control is not self.watched_control:
            control.installEventFilter(self)
            self.watched_control = control

        QTimer.singleShot(0, self.update_floating_window)

    def eventFilter(self, obj, event):
        if obj is self.watched_control and event.type() == QEvent.ParentChange:
            QTimer.singleShot(0, self.update_floating_window)
        elif obj is self.slider_widget and event.type() in (QEvent.Move, QEvent.Resize):
            self.place_resize_handles()

        return super(TweenerUI, self).eventFilter(obj, event)

    def resizeEvent(self, event):
        super(TweenerUI, self).resizeEvent(event)
        self.place_resize_handles()

    def place_resize_handles(self):
        """
        Places the resize handles at the window edges, next to the slider
        """
        row = self.slider_widget.geometry()
        for handle in self.resize_handles:
            x = 0 if handle.left else self.width() - handle.width()
            handle.setGeometry(x, row.y(), handle.width(), row.height())
            handle.raise_()

    def fit_window_height(self, retries=3):
        """
        Sets the height of the floating window to the height of its content. Maya updates the minimum height of the
        window with a delay, so it is tried again if the window did not get small enough.
        """
        try:
            if not self.isVisible() or not self.is_floating():
                return

            window = self.window()

            # update the minimum sizes up to the window now, otherwise the old ones keep it from getting smaller
            widget = self
            while widget is not None:
                if widget.layout() is not None:
                    widget.layout().activate()
                if widget is window:
                    break
                widget = widget.parentWidget()

            height = window.height() - self.height() + self.sizeHint().height()
            if height != window.height():
                window.resize(window.width(), height)
                if window.height() != height and retries > 0:
                    QTimer.singleShot(50, lambda: self.fit_window_height(retries - 1))
        except RuntimeError:
            pass  # the window was deleted before the deferred call

    def set_tab_frame_hidden(self, hidden):
        """
        Turns off the frame of the maya tab widget the window is in, as it fills the background. Restores it when docked.
        """
        tabs = None
        if hidden:
            tabs = self.parentWidget()
            while tabs is not None and not isinstance(tabs, QTabWidget):
                tabs = None if tabs.isWindow() else tabs.parentWidget()

        if self.frameless_tabs is not None and self.frameless_tabs is not tabs:
            try:
                self.frameless_tabs.setDocumentMode(False)
            except RuntimeError:
                pass  # deleted together with the floating window

        self.frameless_tabs = tabs
        if tabs is not None:
            tabs.setDocumentMode(True)

    def update_floating_window(self):
        """
        When floating: removes the title bar and the background (the window is moved by the mode name panel and closed
        from the menu), shows the resize handles next to the slider and fits the window height to the content
        """
        try:
            if not self.isVisible():
                return

            floating = self.is_floating()
            for handle in self.resize_handles:
                handle.setVisible(floating)

            self.set_tab_frame_hidden(floating)

            if floating:
                self.mode_label.setCursor(Qt.SizeAllCursor)
            else:
                self.mode_label.unsetCursor()

            # keep the slider row clear of the handles, they already cover the margin of the main layout
            inset = 0
            if floating:
                inset = max(0, self.resize_handles[0].width() - self.layout().contentsMargins().left())
            self.slider_widget.layout().setContentsMargins(inset, 0, inset, 0)

            if not floating:
                return

            window = self.window()
            if window is not self and not window.windowFlags() & Qt.FramelessWindowHint:
                geometry = window.geometry()
                window.setAttribute(Qt.WA_TranslucentBackground)
                window.setWindowFlags(window.windowFlags() | Qt.FramelessWindowHint)  # hides the window
                window.setGeometry(geometry)
                window.show()

            # deferred, maya may still restore the saved window size
            QTimer.singleShot(0, self.fit_window_height)
        except RuntimeError:
            pass  # the window was deleted before the deferred call

    def is_floating(self):
        control = 'tweenerUIWindowWorkspaceControl'
        try:
            return cmds.workspaceControl(control, exists=True) and cmds.workspaceControl(control, q=True, floating=True)
        except Exception:
            return False

    def mousePressEvent(self, event):
        # the floating window is dragged by the panel with the mode name, which passes its mouse events on
        if (event.button() == Qt.LeftButton and self.mode_label.geometry().contains(event.pos())
                and self.is_floating()):
            event.accept()

            # let the OS move the window like it does from the title bar, it is much smoother than moving it from Qt
            if start_native_window_drag(self.window()):
                return

            # fallback: move the window manually in mouseMoveEvent
            self.window_drag_offset = QCursor.pos() - self.window().frameGeometry().topLeft()
            return

        super(TweenerUI, self).mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.window_drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.window().move(QCursor.pos() - self.window_drag_offset)
            event.accept()
            return

        super(TweenerUI, self).mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.window_drag_offset is not None and event.button() == Qt.LeftButton:
            self.window_drag_offset = None
            event.accept()
            return

        super(TweenerUI, self).mouseReleaseEvent(event)

    def show_popup(self, position):
        button = self.mode_menu_group.button(self.interpolation_mode.idx)
        if button is not None:
            button.setChecked(True)

        self.overshoot_action.setChecked(self.overshoot_btn.isChecked())
        self.live_preview_action.setChecked(self.live_preview_btn.isChecked())

        self.popupMenu.exec_(self.mapToGlobal(position))

    def popup_overshoot_clicked(self, checked):
        self.overshoot_btn.setChecked(checked)
        self.overshoot_button_clicked()

    def popup_live_preview_clicked(self, checked):
        self.live_preview_btn.setChecked(checked)
        self.live_preview_clicked()

    def popup_toolbar_clicked(self, checked):
        self.toolbar_widget.setVisible(checked)
        options.save_toolbar(checked)
        QTimer.singleShot(0, self.fit_window_height)

    def popup_presets_clicked(self, checked):
        self.slider.set_presets_visible(checked)
        options.save_presets(checked)

    def popup_tick_draw_special_clicked(self, checked):
        options.save_tick_draw_special(checked)

    def slider_pressed(self):
        self.dragging = True
        slider_value = self.slider.value() / 100.0

        blend = slider_value / 100.0

        # only update when maya is idle to prevent multiple calls without seeing the result
        self.idle_callback = om.MEventMessage.addEventCallback('idle', self.slider_changed)

        if self.live_preview:
            self.capture_mode_data()

            # disable undo on first call, so we don't get 2 undos in queue
            # both press and release add to the same cache, so it should be safe
            cmds.undoInfo(stateWithoutFlush=False)
            cmds.tweener(t=blend, newCache=True, type=self.interpolation_mode.idx)
            cmds.undoInfo(stateWithoutFlush=True)

            tween.interpolate(blend=blend, mode=self.interpolation_mode)

            if options.load_tick_draw_special():
                tween.tick_draw_special_custom(special=True)

    def slider_changed(self, *args):
        if self.busy or not self.dragging:
            return

        self.busy = True
        slider_value = self.slider.value()

        self.mode_label.setText('%s  %.1f' % (self.interpolation_mode.name, slider_value / 100.0))

        if self.live_preview:
            blend = slider_value / 10000.0
            tween.interpolate(blend=blend, mode=self.interpolation_mode)

            view = omui2.M3dView()
            view = view.active3dView()
            view.refresh()

        QApplication.processEvents()
        self.busy = False

    def slider_released(self):
        self.dragging = False
        slider_value = self.slider.value() / 100.0

        blend = slider_value / 100.0
        if self.live_preview:
            cmds.tweener(t=blend, newCache=False, type=self.interpolation_mode.idx)
        else:
            self.capture_mode_data()
            cmds.tweener(t=blend, newCache=True, type=self.interpolation_mode.idx)

            if options.load_tick_draw_special():
                tween.tick_draw_special_custom(special=True)

        mode = options.load_interpolation_mode()
        default_value = 5000 if mode in options.BlendingMode.between_modes else 0
        self.slider.setValue(default_value)
        self.mode_label.setText(self.interpolation_mode.name)

        om.MEventMessage.removeCallback(self.idle_callback)

    def fraction_clicked(self, value):
        self.capture_mode_data()
        cmds.undoInfo(openChunk=True, chunkName="tweener")
        try:
            cmds.tweener(t=value, newCache=True, type=self.interpolation_mode.idx)
            # cmds.tweener(t=value, newCache=False, type=self.interpolation_mode.idx)
        finally:
            cmds.undoInfo(closeChunk=True)

    def create_frame_spin_box(self, frame, tooltip):
        """
        Creates a field for one of the frames used by the blend to frame modes
        """
        spin_box = QSpinBox()
        spin_box.setRange(-1000000, 1000000)
        spin_box.setValue(int(round(frame)))
        spin_box.setButtonSymbols(QAbstractSpinBox.NoButtons)
        spin_box.setAlignment(Qt.AlignCenter)
        spin_box.setFixedWidth(apply_dpi_scaling(44))
        spin_box.setToolTip(tooltip)
        spin_box.valueChanged.connect(self.blend_frames_changed)
        return spin_box

    def blend_frames_changed(self, *args):
        options.save_blend_frames(self.frame_a_spin.value(), self.frame_b_spin.value())

    def capture_mode_data(self):
        """
        Captures data a mode needs, which can not be gathered from within the tweener command
        """
        if self.interpolation_mode == options.BlendingMode.blend_to_undo:
            animdata.capture_undo_values()

    def load_preferences(self):
        # interpolation mode, the mode buttons are updated by set_mode() after loading preferences
        try:
            self.interpolation_mode = options.load_interpolation_mode()
        except Exception as e:
            sys.stdout.write('# %s\n' % e)
            self.interpolation_mode = options.BlendingMode.between

        # overshoot button checked state
        try:
            self.overshoot_btn.setChecked(options.load_overshoot())
        except Exception as e:
            self.overshoot_btn.setChecked(False)
            sys.stdout.write('# %s\n' % e)

        self.overshoot_button_clicked()  # simulate button click to setup slider values

        # live preview state
        try:
            self.live_preview_btn.setChecked(options.load_live_preview())
        except Exception as e:
            self.live_preview_btn.setChecked(True)
            sys.stdout.write('# %s\n' % e)

        self.live_preview_clicked()  # simulate clicked to setup values

        # visibility of toolbar and preset buttons
        try:
            v_t = options.load_toolbar()
            v_p = options.load_presets()
            v_tds = options.load_tick_draw_special()
            self.toolbar_widget.setVisible(v_t)
            self.toolbar_action.setChecked(v_t)
            self.slider.set_presets_visible(v_p)
            self.preset_action.setChecked(v_p)
            self.tick_draw_special_action.setChecked(v_tds)
        except Exception as e:
            sys.stdout.write('# %s\n' % e)

    def set_mode_button(self):
        button = self.mode_button_group.checkedButton()
        if button is not None:
            self.set_mode(button.mode())

    def set_mode(self, mode):
        """
        Sets the interpolation mode, saves it and updates mode buttons, slider and preset buttons
        """
        options.save_interpolation_mode(mode.idx)
        self.interpolation_mode = mode
        self.sync_mode_buttons()
        self.mode_label.setText(mode.name)
        self.mode_label.setToolTip(mode.tooltip)

        is_frame_mode = mode in options.BlendingMode.frame_modes
        self.frame_a_spin.setVisible(is_frame_mode)
        self.frame_b_spin.setVisible(is_frame_mode)
        QTimer.singleShot(0, self.fit_window_height)  # the frame fields can be higher than the slider

        self.update_slider_range()
        self.update_preset_buttons()

    def sync_mode_buttons(self):
        """
        Checks the mode button matching the current mode, or unchecks all if the mode has no button
        """
        button = self.mode_button_group.button(self.interpolation_mode.idx)
        if button is not None:
            button.setChecked(True)
        else:
            # an exclusive group always keeps one button checked, so disable it while unchecking
            self.mode_button_group.setExclusive(False)
            for b in self.mode_button_group.buttons():
                b.setChecked(False)
            self.mode_button_group.setExclusive(True)

    def overshoot_button_clicked(self):
        # save setting
        checked = self.overshoot_btn.isChecked()
        options.save_overshoot(checked)

        self.update_slider_range()
        self.update_preset_buttons()

    def update_slider_range(self):
        overshoot = options.load_overshoot()
        mode = options.load_interpolation_mode()

        if mode in options.BlendingMode.between_modes:
            min_value = -5000 if overshoot else 0
            max_value = 15000 if overshoot else 10000
            self.slider.setValue(5000)
        else:
            min_value = -20000 if overshoot else -10000
            max_value = 20000 if overshoot else 10000
            self.slider.setValue(0)

        self.slider.setMinimum(min_value)
        self.slider.setMaximum(max_value)

        self.slider.set_overshoot(overshoot)

    def update_preset_buttons(self):
        """
        Updates the preset points drawn on the slider for the current mode and overshoot state
        """
        between = self.interpolation_mode in options.BlendingMode.between_modes

        # four preset points on each side of the center: -100%, -75%, -50%, -25%, 25%, 50%, 75%, 100%
        # between modes are centered at 0.5 with half range 0.5, all other modes are centered at 0 with half range 1
        center, half_range = (0.5, 0.5) if between else (0.0, 1.0)
        steps = (-1.0, -0.75, -0.5, -0.25, 0.25, 0.5, 0.75, 1.0)
        presets = [center + half_range * step for step in steps]

        labels = ['%+d%%' % round(step * 100) for step in steps]

        self.slider.set_presets(presets, labels)

    @staticmethod
    def keyhammer_button_clicked():
        cmds.undoInfo(openChunk=True, chunkName="keyHammer")
        try:
            result = cmds.keyHammer()
        finally:
            cmds.undoInfo(closeChunk=True)

        # API 2.0 seems to always return MPxCommand results as a list
        if isinstance(result, list) and len(result) >= 1:
            result = result[0]

        if not result:
            cmds.undo()

    @staticmethod
    def tick_draw_special_clicked():
        cmds.undoInfo(openChunk=True, chunkName="Changing tick color cannot be undone")
        try:
            tween.tick_draw_special(special=True)
        finally:
            cmds.undoInfo(closeChunk=True)

    @staticmethod
    def tick_draw_normal_clicked():
        cmds.undoInfo(openChunk=True, chunkName="Changing tick color cannot be undone")
        try:
            tween.tick_draw_special(special=False)
        finally:
            cmds.undoInfo(closeChunk=True)

    def live_preview_clicked(self):
        checked = self.live_preview_btn.isChecked()
        self.live_preview = checked

        # save setting
        options.save_live_preview(checked)

    @staticmethod
    def v_separator_layout():
        layout = QVBoxLayout()

        layout.addSpacerItem(
            QSpacerItem(8, 1, QSizePolicy.Fixed, QSizePolicy.Fixed))

        frame = QFrame()
        frame.setFrameShape(QFrame.VLine)
        frame.setFixedWidth(apply_dpi_scaling(20))
        layout.setAlignment(Qt.AlignCenter)
        layout.addWidget(frame)

        layout.addSpacerItem(
            QSpacerItem(8, 1, QSizePolicy.Fixed, QSizePolicy.Fixed))

        return layout


def TweenerUIScript(restore=False):
    """
    Function that gets calls for showing the UI, but also gets called by Maya when the workspace changes, like when
    entering full screen mode.
    """

    global tweener_window

    if tweener_window is None:
        if cmds.workspaceControl('tweenerUIWindowWorkspaceControl', exists=True):
            cmds.deleteUI('tweenerUIWindowWorkspaceControl')

        tweener_window = TweenerUI()
        tweener_window.setObjectName("tweenerUIWindow")

    if restore:
        restored_control = omui.MQtUtil.getCurrentParent()
        mixin_ptr = omui.MQtUtil.findControl(tweener_window.objectName())
        omui.MQtUtil.addWidgetToMayaLayout(int(mixin_ptr), int(restored_control))
    else:
        try:
            tweener_window.show(dockable=True, retain=True,
                                height=tweener_window.sizeHint().height(),
                                checksPlugins=True, requiredPlugin='tweener.py',
                                uiScript="import maya.cmds as cmds;"
                                         "if cmds.pluginInfo('tweener.py', q=True, r=True) "
                                         "and cmds.pluginInfo('tweener.py', q=True, loaded=True) == False: "
                                         "cmds.loadPlugin('tweener.py', quiet=True);"
                                         "cmds.evalDeferred('cmds.tweenerUI(restore=False)', lp=True)")
        except Exception as e:
            sys.stdout.write('Error occured when restoring UI window %s' % str(e))

    # assume this is passed back to the workspace control through the uiScript
    return tweener_window


class ModeButton(QPushButton):
    """
    Subclass for creating the mode buttons (between, towards, curve, default...)
    """

    def __init__(self, label='', icon=None, is_checkable=True,
                 mini_button=False, mode=""):
        super(ModeButton, self).__init__(label)
        self.interpolation_mode = mode

        if mini_button:
            self.setMinimumSize(apply_dpi_scaling(30), apply_dpi_scaling(20))
        else:
            self.setMinimumSize(apply_dpi_scaling(50), apply_dpi_scaling(20))

        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Minimum)
        self.setCheckable(is_checkable)

        if icon:
            if mini_button:
                self.setFixedSize(apply_dpi_scaling(20), apply_dpi_scaling(20))
            else:
                self.setFixedSize(apply_dpi_scaling(40), apply_dpi_scaling(20))

            self.setContentsMargins(0, 0, 0, 0)
            path = g.plugin_path + '/' + icon
            qicon = QIcon(path)
            self.setIconSize(QSize(apply_dpi_scaling(20),
                                   apply_dpi_scaling(20)))  # icons are designed to fit 16x16 but with 2px padding
            self.setIcon(qicon)

    def mode(self):
        return self.interpolation_mode


def start_native_window_drag(window):
    """
    Hands moving a top level window to the OS, so it is as smooth as dragging the title bar.
    Returns False if that is not possible.
    """
    if os.name == 'nt':
        # same as pressing the mouse on the title bar: Qt's startSystemMove does nothing in Maya's floating window
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            user32.GetAncestor.restype = wintypes.HWND
            user32.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
            user32.SendMessageW.argtypes = [wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM]

            hwnd = user32.GetAncestor(wintypes.HWND(int(window.winId())), 2)  # GA_ROOT
            if hwnd:
                user32.ReleaseCapture()
                user32.SendMessageW(hwnd, 0x00A1, 2, 0)  # WM_NCLBUTTONDOWN, HTCAPTION, returns when released
                return True
        except Exception as e:
            sys.stdout.write('# %s\n' % e)

        return False

    handle = window.windowHandle()
    return handle is not None and hasattr(handle, 'startSystemMove') and handle.startSystemMove()


class ResizeHandle(QWidget):
    """
    Zone at the left or right edge of the frameless floating window for changing its width. It resizes the window from
    Qt: the OS can not resize it, as a window without title bar has no sizing frame.
    """

    def __init__(self, parent, left):
        super(ResizeHandle, self).__init__(parent)

        self.left = left
        self.setFixedWidth(apply_dpi_scaling(12))
        self.setCursor(Qt.SizeHorCursor)
        self.setToolTip('Resize')

        self.drag_start = None  # (cursor x, window geometry) while resizing
        self.hovered = False
        self.dot_color = QColor(255, 255, 255, 70)
        self.dot_hover_color = QColor(255, 255, 255, 160)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), CLICKABLE_COLOR)
        painter.setPen(Qt.NoPen)

        # panel behind the dots, keeps them visible on any background
        width = apply_dpi_scaling(8, asfloat=True)
        corner = apply_dpi_scaling(2, asfloat=True)
        painter.setBrush(PANEL_COLOR)
        painter.drawRoundedRect(QRectF((self.width() - width) / 2.0, 0, width, self.height()), corner, corner)

        painter.setBrush(self.dot_hover_color if self.hovered or self.drag_start else self.dot_color)

        # a column of dots
        radius = apply_dpi_scaling(1, asfloat=True)
        step = apply_dpi_scaling(4, asfloat=True)
        for row in (-1, 0, 1):
            painter.drawEllipse(QPointF(self.width() / 2.0, self.height() / 2.0 + row * step), radius, radius)

        painter.end()

    def enterEvent(self, event):
        self.hovered = True
        self.update()
        super(ResizeHandle, self).enterEvent(event)

    def leaveEvent(self, event):
        self.hovered = False
        self.update()
        super(ResizeHandle, self).leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return super(ResizeHandle, self).mousePressEvent(event)

        event.accept()
        self.drag_start = (QCursor.pos().x(), self.window().geometry())

    def mouseMoveEvent(self, event):
        if self.drag_start is None:
            return super(ResizeHandle, self).mouseMoveEvent(event)

        start_x, start = self.drag_start
        self.resize_window(start, QCursor.pos().x() - start_x)
        event.accept()

    def resize_window(self, start, delta):
        """
        Moves the window edge of this handle by delta pixels from the start geometry, the other edge stays in place
        """
        window = self.window()
        content = self.parentWidget()
        border = window.width() - content.width()
        min_width = max(window.minimumWidth(),
                        border + max(content.minimumWidth(), content.minimumSizeHint().width()))

        width = max(min_width, start.width() + (-delta if self.left else delta))
        x = start.x() + start.width() - width if self.left else start.x()
        window.setGeometry(x, start.y(), width, start.height())

    def mouseReleaseEvent(self, event):
        self.drag_start = None
        self.update()
        super(ResizeHandle, self).mouseReleaseEvent(event)


class PresetSlider(QSlider):
    """
    Horizontal slider with clickable preset points drawn directly on its groove.
    Dragging the handle blends interactively, clicking a preset point applies that preset value.
    """

    presetClicked = Signal(float)

    def __init__(self, groove_height, groove_margin, handle_size, parent=None):
        super(PresetSlider, self).__init__(Qt.Horizontal, parent)

        self.groove_height = groove_height
        self.groove_margin = groove_margin
        self.handle_size = handle_size

        self.presets = []
        self.preset_labels = []
        self.presets_visible = True
        self.overshoot = False
        self.hover_index = -1

        self.groove_color = QColor('#2B2B2B')
        self.overshoot_color = QColor('#48AAB5')  # maya teal
        self.point_color = QColor(189, 189, 189, 120)
        self.point_hover_color = QColor('#DF6E41')  # maya orange

        self.setMouseTracking(True)

    def set_presets(self, presets, labels=None):
        self.presets = list(presets)
        self.preset_labels = list(labels) if labels else ['%g%%' % round(p * 100.0, 2) for p in self.presets]
        self.hover_index = -1
        self.update()

    def set_presets_visible(self, visible):
        self.presets_visible = visible
        self.hover_index = -1
        self.setToolTip('')
        self.update()

    def set_overshoot(self, overshoot):
        self.overshoot = overshoot
        self.update()

    def value_to_x(self, value):
        """
        Horizontal pixel position of the handle center for a slider value
        """
        span = self.width() - 2 * self.groove_margin - self.handle_size
        pos = QStyle.sliderPositionFromValue(self.minimum(), self.maximum(), int(round(value)), max(0, span))
        return self.groove_margin + self.handle_size / 2.0 + pos

    def preset_x(self, preset):
        return self.value_to_x(preset * 10000.0)

    def handle_rect(self):
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        return self.style().subControlRect(QStyle.CC_Slider, opt, QStyle.SC_SliderHandle, self)

    def preset_at(self, pos):
        """
        Index of the preset point under the mouse, or -1. The handle has priority so it can always be dragged.
        """
        if not self.presets_visible or self.handle_rect().contains(pos):
            return -1

        best_index = -1
        best_distance = apply_dpi_scaling(6)
        for i, preset in enumerate(self.presets):
            distance = abs(pos.x() - self.preset_x(preset))
            if distance <= best_distance:
                best_index = i
                best_distance = distance

        return best_index

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), CLICKABLE_COLOR)

        # groove
        groove = QRectF(self.groove_margin, (self.height() - self.groove_height) / 2.0,
                        self.width() - 2 * self.groove_margin, self.groove_height)
        radius = self.groove_height / 2.0

        if self.overshoot:
            gradient = QLinearGradient(groove.left(), 0, groove.right(), 0)
            gradient.setColorAt(0.25, self.overshoot_color)
            gradient.setColorAt(0.250001, self.groove_color)
            gradient.setColorAt(0.75, self.groove_color)
            gradient.setColorAt(0.750001, self.overshoot_color)
            brush = QBrush(gradient)
        else:
            brush = QBrush(self.groove_color)

        painter.setPen(Qt.NoPen)
        painter.setBrush(brush)
        painter.drawRoundedRect(groove, radius, radius)

        # preset points
        if self.presets_visible:
            center_y = groove.center().y()
            point_radius = apply_dpi_scaling(2, asfloat=True)
            hover_radius = apply_dpi_scaling(3.5, asfloat=True)

            for i, preset in enumerate(self.presets):
                x = self.preset_x(preset)
                if i == self.hover_index:
                    painter.setBrush(self.point_hover_color)
                    painter.drawEllipse(QPointF(x, center_y), hover_radius, hover_radius)
                else:
                    painter.setBrush(self.point_color)
                    painter.drawEllipse(QPointF(x, center_y), point_radius, point_radius)

        painter.end()

        # the stylesheet draws the handle on top, its groove is transparent
        super(PresetSlider, self).paintEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            index = self.preset_at(event.pos())
            if index != -1:
                self.presetClicked.emit(self.presets[index])
                event.accept()
                return

        super(PresetSlider, self).mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not self.isSliderDown():
            index = self.preset_at(event.pos())
            if index != self.hover_index:
                self.hover_index = index
                if index != -1:
                    self.setToolTip(self.preset_labels[index])
                else:
                    self.setToolTip('')
                self.update()

        super(PresetSlider, self).mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self.hover_index != -1:
            self.hover_index = -1
            self.update()

        super(PresetSlider, self).leaveEvent(event)


def apply_dpi_scaling(value, asfloat=False):
    if hasattr(cmds, 'mayaDpiSetting'):
        scale = cmds.mayaDpiSetting(query=True, realScaleValue=True)
        result = scale * value
    else:
        result = value

    if asfloat:
        return result
    else:
        return int(round(result))
