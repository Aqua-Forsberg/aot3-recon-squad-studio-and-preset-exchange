# AOT3 Recon Squad Studio and Preset Exchange

> [!NOTE]
> **ScoutLooks Face Test 2** is an optional pre-release for [Recon Squad Studio 1.3.3](https://github.com/Aqua-Forsberg/aot3-recon-squad-studio-and-preset-exchange/releases/tag/v1.3.3). It retries face materials that fail to attach and protects texture inputs while another scout is loading.
>
> [Download Face Test 2](https://github.com/Aqua-Forsberg/aot3-recon-squad-studio-and-preset-exchange/releases/tag/v1.3.3-face-test-2) · [Test and restore instructions](ScoutLooks%20-%20Face%20Test%202/START%20HERE.txt) · [Build the test plug-in](Recon%20Squad%20Studio/source/BUILD.txt)

Two Windows tools for custom characters in *Attack on Titan 3*. Recon Squad Studio gives recruited scouts individual names, appearances and portraits. Preset Exchange lets players share a character design between saves, including designs made in the Steam demo.

[1.3.3 release notes](https://github.com/Aqua-Forsberg/aot3-recon-squad-studio-and-preset-exchange/releases/tag/v1.3.3) · [Studio guide](Recon%20Squad%20Studio/START%20HERE.txt) · [Preset Exchange guide](AOT3%20Preset%20Exchange/START%20HERE.txt)

**[Download both tools](https://github.com/Aqua-Forsberg/aot3-recon-squad-studio-and-preset-exchange/releases/download/v1.3.3/AOT3-Recon-Squad-Studio-and-Preset-Exchange-1.3.3.zip)** · [Studio 1.3.3](https://github.com/Aqua-Forsberg/aot3-recon-squad-studio-and-preset-exchange/releases/download/v1.3.3/Recon-Squad-Studio-1.3.3.zip) · [Preset Exchange 1.0](https://github.com/Aqua-Forsberg/aot3-recon-squad-studio-and-preset-exchange/releases/download/v1.3.3/AOT3-Preset-Exchange-1.0.zip)

## Recon Squad Studio 1.3.3

Each recruit keeps a copy of the assigned preset. A single preset slot can supply a whole squad, one design at a time. Replacing the design in that slot leaves existing scouts unchanged.

- **Names** can be changed independently of appearance. The roster displays full names. Overhead labels, the deployment map, conversations and mission callouts use first names.
- **Portraits** are rendered from the assigned look and the game's character creator assets. The preview shows both the full portrait and the minimap icon. **Show other side** switches the camera to reveal details such as an earring, scar or braid.
- **Recon Squad 99** optionally raises the recruitment limit from 50 to 99. The deployment limit stays the same. Back up the save before exceeding 50 recruits and keep the cap installed for that save.

### Face texture fix in 1.3.3

A slow load could leave several custom scouts without face textures on their 3D models. ScoutLooks now waits for the player's face texture to finish loading. It can apply a completed texture to one scout while another scout's face is still rendering.

After upgrading, close AOT3 and choose **Load roster** followed by **Apply mod** in Studio. This installs ScoutLooks 1.3.2 and keeps existing assignments and portrait settings.

### Portraits

Both views use the same 40° angle and crop. Switching sides reveals details on the opposite cheek or ear. Tall hairstyles get more headroom, and the shallower turn keeps more of the far eye visible behind bangs.

Studio uses the selected head and saved face settings to shape the eyes, eyelids, lips, jaw and ears. Makeup, scars and under-eye contours follow the face. Eyebrows and facial hair use their saved colors.

Portraits also use the selected top, jacket, goggles and earring placement. In **Preview portrait**, choose **Show cape** to use the scout’s saved cape color. The cape covers the goggles and part of the collar. Choose **Stage portrait** to keep the cape and camera settings for that scout.

To refresh existing portraits, select **Automatic portraits** and choose **Apply mod** with the game closed. Studio uses each recruit’s stored copy, even if the original preset slot has since been reused.

## Preset Exchange 1.0

**Export selected look** saves the active character or a numbered preset as an `.aot3look` file. **Import into slot** writes the design to one of the ten full-game preset slots. Preset Exchange backs up the appearance file before each import. **Restore slot** restores just the selected slot.

The Steam demo supports export. The [demo setup](AOT3%20Preset%20Exchange/START%20HERE.txt) uses the loader runtime in a separate tools folder. The recipient can import the file into a full-game save and assign that preset to a scout.

## Installation and upgrades

1. Close the game and both tools. Install the [full AOT3 Mod Loader package](https://aot3-ai-companions-docs.pages.dev/install/) beside `AOT3.exe`. The launchers use its Python runtime with Tk, NumPy and Pillow.
2. Extract the combined download or either individual tool beside `AOT3.exe`. For an upgrade, replace the tool folders and keep `aot3mods` and `plugins` in place.
3. Run `Open Recon Squad Studio.cmd` or `Open Preset Exchange.cmd` and select the intended save. Manual saves and autosaves can contain different presets.
4. In Studio, choose **Apply mod** once after upgrading to install ScoutLooks 1.3.2. Existing names and appearance assignments carry over. Restart the game after applying changes.

## How it works

### Scout identity and appearance

[`roster.py`](Recon%20Squad%20Studio/studio/roster.py) reads recruited characters from the selected save. [`profiles.py`](Recon%20Squad%20Studio/studio/profiles.py) pairs each appearance with the recruit's serial number and original identity fields. Studio writes these records to `aot3mods/ScoutLooks/scouts.bin`. The preset slot number records where the design came from.

[`scouts.c`](Recon%20Squad%20Studio/source/scouts.c) matches those records to characters as the game builds their models. [`scout_faces.h`](Recon%20Squad%20Studio/source/scout_faces.h) gives each assigned scout a separate face material so features such as blush, scars and hairline color follow the assigned look.

The plug-in checks the scene's face material and graphics fence before starting each scout's loading timer. During long waits it checks periodically and logs the pending resource in `ScoutLooks.log`. Before using a finished texture, it checks that other faces use separate render targets.

### Names and portraits

[`scout_names.h`](Recon%20Squad%20Studio/source/scout_names.h) formats roster labels from `names.bin`. [`scout_speakers.h`](Recon%20Squad%20Studio/source/scout_speakers.h) resolves a speaker from the active character. When a queued message outlives that character, the original name and portrait must identify a single recruit. Ambiguous messages keep their original label.

[`portrait.py`](Recon%20Squad%20Studio/studio/portrait.py) poses the character's head, hair and accessories and renders a transparent 256 px portrait. [`portraits.py`](Recon%20Squad%20Studio/studio/portraits.py) assigns texture slots. [`portrait_pack.py`](Recon%20Squad%20Studio/studio/portrait_pack.py) builds the loader's portrait pack and resource index. [`scout_hud.h`](Recon%20Squad%20Studio/source/scout_hud.h) selects the assigned portrait in the game UI.

[`creator_pose.py`](Recon%20Squad%20Studio/studio/creator_pose.py) reads the game’s face editing tables and applies the saved slider values to the head skeleton. [`expression.py`](Recon%20Squad%20Studio/studio/expression.py) assembles the eyelids, lips and ears using the head model’s texture coordinates. [`eyes.py`](Recon%20Squad%20Studio/studio/eyes.py) positions the eyes, eyelashes and brows on the posed head.

[`marks.py`](Recon%20Squad%20Studio/studio/marks.py) places face paint on the skin. [`uniform.py`](Recon%20Squad%20Studio/studio/uniform.py) selects clothing meshes for the saved top and jacket. Studio stores the camera and cape choices in `mirrors.bin` and `capes.bin` alongside the scout assignments.

### Save handling

Studio reads the roster and presets and writes changes to mod files. Preset Exchange edits the appearance data in `00000003.bin`. [`exchange.py`](AOT3%20Preset%20Exchange/exchange/exchange.py) validates each design and checks the written appearance against the imported values. [`savecodec.py`](AOT3%20Preset%20Exchange/exchange/savecodec.py) rebuilds the appearance data while preserving the other slots.

## Compatibility

The tools target the Steam Windows x64 builds listed in the setup guides. ScoutLooks verifies the game build and checks each group of game calls before enabling a feature.

Studio uses eleven spare portrait slots first. Larger sets can reuse textures shared with other saves or recruits added later. Reapply after roster changes. Some DLC accessories and scripted portraits use unsupported assets. The portrait renderer uses a neutral expression and fixed lighting. Shoulder proportions and accessory placement are approximate. Long hair can overlap a cape, and special outfits can fall back to a standard top.

For missing face textures, copy `ScoutLooks.log` from the game folder before restarting AOT3. Each launch starts a new log.

## Building ScoutLooks

The [build guide](Recon%20Squad%20Studio/source/BUILD.txt) covers the Zig 0.13.0 compiler command, plug-in modules and SHA-256 verification. The editors run from the Python files in their respective tool folders.

### SHA-256 for 1.3.3

| File | SHA-256 |
| --- | --- |
| `AOT3-Recon-Squad-Studio-and-Preset-Exchange-1.3.3.zip` | `aba7e23054e991ba6062a0e18fe503ffbdb93c46e086998809f0a8dfaded8890` |
| `Recon-Squad-Studio-1.3.3.zip` | `4d3502e7ec0785f6b039857a75deb3ee0257895ade7c963fef4746652b3b5342` |
| `AOT3-Preset-Exchange-1.0.zip` | `0d71f95e776f856c5749c33583ddc44c2ffe007d9b51e06e3f70773b899b6a8e` |
| `ScoutLooks.dll` | `ad943d89ed550a1b0a4661197d25d244e28a17e6a1c0943959538477d701fe98` |
