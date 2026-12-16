# Tweener <img src="icons/tweener-icon.svg" width="32px" height="32px">

<p style="text-align: center">
<img alt="tweener screenshot" src="images/tweener-screenshot.png" width="50%" height="auto">
</p>

Tweener has nothing to do with young people, basketball or [that tennis move between your legs](https://en.wikipedia.org/wiki/Tweener_(tennis)).

Instead, Tweener is a tool similar to TweenMachine or aTools/animBot. It allows you to quickly create in-betweens or adjust 
existing keys by interpolating towards adjacent keyframes, and can speed-up your workflow when creating breakdowns and 
in-betweens.

I am an animator myself and so I very much tailor the tool to my own needs.

## Requirements

Maya 2017 Update 3 or later.

## Installation

Download [tweener-install.py](https://github.com/monoteba/maya-tweener/raw/master/tweener-install.py) (right-click, save link as...) and drag 
the file into Maya's viewport. Make sure it is a `.py` file and not a `.txt` file.

If you prefer to manually install the plug-in, refer to the "Installation" page in the [wiki](https://github.com/monoteba/maya-tweener/wiki).

## Documentation

Please refer to the [wiki](https://github.com/monoteba/maya-tweener/wiki).

## Getting Started

After installing Tweener, click the shelf button <img src="icons/tweener-icon.svg" width="32px" height="32px">

Alternatively, you can execute `tweener` as a MEL command.

Tweener is quite simple. Select the tween mode and drag the slider to interpolate between poses. I'll encourage you to 
explore each type. See the description of each mode below.

![tweener overview](images/tweener-overview.png)

![demo](images/tweener-demo.gif)

### Blend Modes

|                         Icon                         | Mode    | Description                                                             |
|:----------------------------------------------------:|:--------|:------------------------------------------------------------------------|
| <img src="icons/between.svg" width="20" height="20"> | Tweener | Interpolates between two adjacent keys, ignoring the current key.       |
| <img src="icons/towards.svg" width="20" height="20"> | Blend to Neighbors | Interpolates towards two adjacent keys based on the current key. |
| <img src="icons/average.svg" width="20" height="20"> | Average | Interpolates towards the average value of the selected keys.            |
|  <img src="icons/curve.svg" width="20" height="20">  | Curve   | Interpolates along the curve formed by the two adjacent keys' tangents. |
| <img src="icons/default.svg" width="20" height="20"> | Blend to Default | Interpolates towards or away from the default value of each attribute. |

The following modes are only available from the mode drop-down. They work like the corresponding animBot sliders.

| Icon | Mode | Description |
|:----:|:-----|:------------|
| <img src="icons/tweener-world-space.svg" width="20" height="20"> | Tweener World Space | Like Tweener, but blends the world space position and rotation of objects, ignoring the hierarchy. |
| <img src="icons/towards-world-space.svg" width="20" height="20"> | Blend to Neighbors World Space | Like Blend to Neighbors, but in world space. |
| <img src="icons/blend-buffer.svg" width="20" height="20"> | Blend to Buffer | Blends keys to the Graph Editor buffer curves (Curves > Buffer Curve Snapshot). |
| <img src="icons/blend-ease.svg" width="20" height="20"> | Blend to Ease | Gradually blends the current keys to a perfect ease in (left) or ease out (right). |
| <img src="icons/blend-frame.svg" width="20" height="20"> | Blend to Frame | Blends keys to the pose at frame A (left) or frame B (right), set in the fields next to the slider. |
| <img src="icons/blend-frame-world-space.svg" width="20" height="20"> | Blend to Frame World Space | Like Blend to Frame, but in world space. |
| <img src="icons/blend-infinity.svg" width="20" height="20"> | Blend to Infinity | Blends keys to the continued motion of the next (left) or previous (right) key, through the curve infinity at the ends. |
| <img src="icons/blend-infinity-world-space.svg" width="20" height="20"> | Blend to Infinity World Space | Like Blend to Infinity, but continues the world space motion. |
| <img src="icons/blend-undo.svg" width="20" height="20"> | Blend to Undo | Gradually undoes the last change of the animation (right) or exaggerates it (left). |
| <img src="icons/connect-neighbors.svg" width="20" height="20"> | Connect to Neighbors | Offsets the keys as a whole, so the first key meets the key on its left (left) or the last key meets the key on its right (right). With a single key or just the current frame, all keys after it (left) or before it (right) move along. |
| <img src="icons/ease-in-out.svg" width="20" height="20"> | Ease In \| Out | Recalculates the keys in a perfect ease in (left) or ease out (right) between the adjacent keys, ignoring the current values. |
| <img src="icons/gap-stitcher.svg" width="20" height="20"> | Gap Stitcher | Smooths the biggest jump (the gap) into an ease in ease out transition, while maintaining the animation details. |
| <img src="icons/noise-wave.svg" width="20" height="20"> | Noise \| Wave | Adds random noise (left) or an alternating wave (right) based on the value range of the keys. |
| <img src="icons/pull-push.svg" width="20" height="20"> | Pull \| Push | Pulls keys towards (left) or pushes them away (right) from the straight line between the adjacent keys. |
| <img src="icons/simplify-bake.svg" width="20" height="20"> | Simplify \| Bake Keys | Removes the keys that change the curve shape the least (left) or bakes keys in between (right). Requires at least two keys. |
| <img src="icons/smooth-rough.svg" width="20" height="20"> | Smooth \| Rough | Smooths (left) or roughens (right) keys based on their neighbour keys. |
| <img src="icons/time-offsetter.svg" width="20" height="20"> | Time Offsetter | Offsets the timing without moving the keys. The full slider equals 10 frames. |
| <img src="icons/time-offsetter-stagger.svg" width="20" height="20"> | Time Offsetter Stagger | Like Time Offsetter, but spreads the offset over the objects in order of selection. |
| <img src="icons/scale-average.svg" width="20" height="20"> | Scale From Average | Scales keys around the middle of their value range. |
| <img src="icons/scale-default.svg" width="20" height="20"> | Scale From Default | Scales keys around the default value of each attribute. |
| <img src="icons/scale-frame.svg" width="20" height="20"> | Scale From Frame | Scales keys around the value at the current frame. |
| <img src="icons/scale-neighbor-left.svg" width="20" height="20"> | Scale From Neighbor Left | Scales keys around the value of the adjacent key on the left. |
| <img src="icons/scale-neighbor-right.svg" width="20" height="20"> | Scale From Neighbor Right | Scales keys around the value of the adjacent key on the right. |

### Additional Buttons

|                           Icon                            | Name               | Description                                                                                                                                                                                   |
|:---------------------------------------------------------:|:-------------------|:----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
|  <img src="icons/overshoot.svg" width="20" height="20">   | Overshoot          | Extends the interpolation from `[-100:100]` to `[-200:200]` and allows you to go past the target.                                                                                             |
|  <img src="icons/keyhammer.svg" width="20" height="20">   | Key Hammer         | Adds a key for all attributes, wherever a key is already set. This ensures that all attributes are keyed on all keyframes. Useful if you think like a traditional animator or need to retime. |
| <img src="icons/tick-special.svg" width="20" height="20"> | Special Tick Color | Sets the current frame, selected keys, or time range to the special keyframe tick color. Caution: This cannot be undone!                                                                      |
| <img src="icons/tick-normal.svg" width="20" height="20">  | Normal Tick Color  | Sets the current frame, selected keys, or time range to the normal keyframe tick color. Caution: This cannot be undone!                                                                       |
| <img src="icons/live-preview.svg" width="20" height="20"> | Live Preview       | Toggles live preview when dragging slider.                                                                                                                                                    |

### Other Options

A few additional options can be accessed by right-clicking anywhere in the window.

The toolbar and preset button can be shown or hidden for a smaller window.

Keys can automatically use the _special tick color_. This applies to both new and existing keys. Caution: Modifying key colors cannot currently be undone! Note also, that due to a limitation in Maya, the selected range in the Time Slider panel will be lost when modifying the key color.

<p align="center">
<img src="images/tweener-options.png" width="50%" height="auto">
</p>

## Known Issues

Please refer to the [issues](https://github.com/monoteba/maya-tweener/issues) page for known issues.

## Licensing

Tweener is licensed under the **GNU General Public License v3.0**. See the [license file](LICENSE) for more information.

## Support Development

If this tool brings you joy, you can share it with your friends or buy me a coffee with the button below.  

<a href="https://www.buymeacoffee.com/O6Q5vN9" target="_blank"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" style="height: 60px !important;width: 217px !important;" ></a>

Knowing that someone finds it useful greatly motivates me :)
