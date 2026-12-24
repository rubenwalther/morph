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
| `video_stumm` | `true` | no voice in the video; the speech bubble still shows every sentence |
| `video_untertitel` | `true` | a caption at the bottom shows what you said, for viewers without sound |

**The figure blinks briefly in your recording.** Before each of its own screenshots the overlay hides itself again and confirms that to Morph; only then is the screenshot taken (up to 0.6 s while it waits for a still screen). Without that confirmation within 0.3 s there is no screenshot, and video mode switches itself off.

The other way round, "Copy the board" makes the overlay visible for exactly one picture, also outside video mode. The figure and the speech bubble are gone for that moment, and a thin line flashes around what is being copied.
