# Video mode

[Back to the README](../README.md)

Normally the figure is hidden from all screen captures, so Claude never sees it on its screenshots. The same hides it from OBS and the Xbox Game Bar.

To film Morph:

1. Say "Video mode on" ("Videomodus an"), or turn on "Visible in recordings" in the app window under Look.
2. Record with OBS.
3. Say "Video mode off" when you are done.

Both take effect at once, also while it is working on something. Without push-to-talk it asks first, after the current task.

| Setting under `[buehne]` | Default | Meaning |
|---|---|---|
| `videomodus` | `false` | the figure is visible in recordings |
| `video_stumm` | `true` | no voice in the video; the speech bubble still shows every sentence. `false`: it talks. Just tell it, or use "Silent in videos" in the app window under Look |
| `video_untertitel` | `true` | a caption at the bottom shows what you said, for viewers without sound |

**The figure stays in your recording**, also while Morph takes its own screenshots. Claude still never sees it: Morph knows where it is drawing and replaces exactly those spots with the picture of the window below. It checks all around each spot that this window really shows what is on the screen; a spot it cannot replace turns grey in Claude's picture. This is new and [experimental](known-limits.md#watching-along-and-video-mode-without-blinking); "Check yourself" measures on your PC whether it works there.

When it does not work, the old way takes over and the figure blinks once: the overlay hides itself and confirms that to Morph, and only then is the screenshot taken. Without that confirmation within 0.3 s there is no screenshot, and video mode switches itself off. To always use the old way, set `ohne_blinzeln = false` under [`[versuche]`](configuration.md#versuche-experiments).

**You see that it is on:** a thin, calm edge runs around the screen the figure is on. Only you see it: it is kept out of the recording, and out of Claude's pictures.

**When you share a screen** in Discord or Teams with video mode on and two screens, the figure comes to the screen you are working on. Say "Stay on the left screen" ("Bleib auf dem linken Bildschirm"), and it stays there.

The other way round, "Copy the board" makes the overlay visible for exactly one picture, also outside video mode. The figure and the speech bubble are gone for that moment, and a thin line flashes around what is being copied.
