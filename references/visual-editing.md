# Visual Editing

Start with the actual delivery timeline. Identify the new information each shot needs to give and the people, movements, objects, or spatial relationships that need to be visible together. Choose the canvas for each requested delivery format based on the user and viewing context. If the aspect ratio is open, try the opening, most important interaction, and ending before choosing a frame that preserves them. Use [editing aesthetics](editing-aesthetics.md) to find relevant principles or references for framing and rhythm.

## Choose layout and cut points

- Let subject placement and the amount of information guide the layout. Fill the frame if the main information fits. When important subjects sit at opposite edges, keep the full image or use a consistent matte and margins. Put text in a readable area clear of faces, hands, and important objects.
- Cut according to what happens between shots. For a cut on action, check direction, gesture, and chronology. When people take turns, leave the handoff or new start visible. To show another person's reaction, the picture can cut to them while the previous line finishes in sound. Give viewers a recognizable view, label, or sound lead-in at a change of time or place.
- Watch a straight cut first. Use a dissolve or another effect when it expresses a change in time, attention, or emotion. For a quieter moment, let the score recede so viewers can hear the location and the pause. When matching composition across separate takes, preserve verified timing and place. Check reactions against the same scene and moment. A Live Photo can settle on its corresponding still once the action lands.

## Crop photos and videos

For photos, choose a crop at the delivery aspect ratio and check other burst or Live Photo frames. Zoom in to check the faces, gestures, objects, and focus the edit needs. For a push or pull, check the beginning, the tightest crop, and the ending. Each should guide the viewer to the purpose of that shot.

For video, watch from the start of the action through the response and choose a crop that accommodates its movement. Sample the beginning, the changing action, and the ending for faces, hands, and objects. Check what captions cover. If a fixed crop cannot hold the action, reframe at a natural point, follow with keyframes, or keep the full view. When the group action matters, keep the participants visible and preserve the location audio.

## Combine portrait and landscape in one edit

Preserve the source's displayed aspect ratio within the delivery canvas. At a portrait, landscape, or still boundary, compare the subject's size, position, and movement before choosing the frame. For the same action, keep the subject's location and scale consistent. A change in shot scale can express a change in space or emotion, with action or location sound carrying the viewer across. Use Fill if it preserves key expressions, gestures, and setting. Use Fit when several people matter or the subject moves outside a cropped frame. For a less abrupt change in edges, try consistent margins, matte color, and text placement across the run of shots. Review the sequence at the actual viewing size. For another output aspect ratio, recheck the key shots from the same timeline.

The local renderer uses Fit by default. Set `framing` to fill the canvas, choose a static crop, or add a push or pull. For more complex motion or a custom matte, precompose locally in HyperFrames. Import the result at the delivery aspect ratio and frame rate. Record the original and timecode, and choose parameters for the actual source and canvas. [Local titles, transitions, and framing](hyperframes.md#animated-titles-transitions-and-framing) · [Apple's Fit and Fill guide](https://support.apple.com/en-ca/guide/final-cut-pro/ver3363b44e/mac)

## Look up a technique and apply it in the edit

When the available footage is difficult to use or an edit falls short, identify the visible issue in the current timeline. Use the specific problem to find official docs, a tutorial, or a public reference you can verify. Work out what the technique needs from the footage and where it fits. Apply it locally to the current shot as a crop, cut, effect, or precomposition. Export it with the neighboring shots, captions, and sound. Check whether viewers can see what they need to see, adjust the result, and write the choice back to `cut.json`.

First consider how the technique changes the viewer's attention, feeling, or rhythm. Look up the steps for the particular crop, cut point, or layout when ready to apply it. Process private originals and previews locally. [Editing aesthetics](editing-aesthetics.md) · [Local polish tools](hyperframes.md)

For choices that affect understanding, use the shot's `note` to say what needed to remain visible and what you did. If you used a reference, record the technique you applied, the link, and the export timecode. Recheck the altered shots and cuts in the final MP4. [Review the exported MP4](../SKILL.md#review-the-exported-mp4-scene-by-scene)
