# AOT3 Recon Squad Studio and Preset Exchange

Two Windows tools for custom characters in *Attack on Titan 3*. Recon Squad Studio gives recruited scouts individual names, appearances and portraits. Preset Exchange lets players share a character design between saves, including designs made in the Steam demo.

[1.3.4 release notes](https://github.com/Aqua-Forsberg/aot3-recon-squad-studio-and-preset-exchange/releases/tag/v1.3.4) · [Studio guide](Recon%20Squad%20Studio/START%20HERE.txt) · [Preset Exchange guide](AOT3%20Preset%20Exchange/START%20HERE.txt)

**[Download both tools](https://github.com/Aqua-Forsberg/aot3-recon-squad-studio-and-preset-exchange/releases/download/v1.3.4/AOT3-Recon-Squad-Studio-and-Preset-Exchange-1.3.4.zip)** · [Studio 1.3.4](https://github.com/Aqua-Forsberg/aot3-recon-squad-studio-and-preset-exchange/releases/download/v1.3.4/Recon-Squad-Studio-1.3.4.zip) · [Preset Exchange 1.0](https://github.com/Aqua-Forsberg/aot3-recon-squad-studio-and-preset-exchange/releases/download/v1.3.4/AOT3-Preset-Exchange-1.0.zip)

[Скачать Studio с инструкцией на русском](https://github.com/Aqua-Forsberg/aot3-recon-squad-studio-and-preset-exchange/releases/download/v1.3.4/Recon-Squad-Studio-1.3.4-clarkkent-RU-1.0.3.zip) · [Русификатор clarkkent 1.0.3 и установка](README-RU.md)

## Recon Squad Studio 1.3.4

Each recruit keeps a copy of the assigned preset. A single preset slot can supply a whole squad, one design at a time. Replacing the design in that slot leaves existing scouts unchanged.

- **Names** can be changed independently of appearance. The roster displays full names. Overhead labels, the deployment map, conversations and mission callouts use first names.
- **Portraits** are rendered from the assigned look and the game's character creator assets. The preview shows both the full portrait and the minimap icon. **Show other side** switches the camera to reveal details such as an earring, scar or braid.
- **Recon Squad 99** optionally raises the recruitment limit from 50 to 99. The deployment limit stays the same. Back up the save before exceeding 50 recruits and keep the cap installed for that save.

### What's new in 1.3.4

ScoutLooks checks whether each scout's face material reached the model and retries an incomplete attachment. When two faces share temporary data during loading, the second waits until its data is available. These checks cover the loading failures investigated in Face Test 2.

Studio also reads rosters translated by clarkkent 1.0.3. It keeps the translated menu graphics when building automatic portraits. [Инструкция на русском](README-RU.md)

To update from 1.3.3, Face Test 2 or the compatibility build, close the game, replace the **Recon Squad Studio** folder, then choose **Load roster** and **Apply mod**. Studio backs up the old plug-in and installs ScoutLooks 1.3.4. The Russian fixes are part of every 1.3.4 download of Studio.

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
4. In Studio, choose **Apply mod** once after upgrading to install ScoutLooks 1.3.4. Existing names and appearance assignments carry over. Restart the game after applying changes.

### Combining mods

Install the other mods first. After changing outfits or accessories, run the relevant installers again in the order below and finish with **Apply mod** in Studio.

| Mod | Setup |
| --- | --- |
| Skill Capacity +500 (BPS 0.2) | Apply the skill patch first. In Studio, select **Install Recon Squad 99** or **Refresh Recon Squad 99**. Confirm that the review includes the bonus. Refresh again after removing the bonus. |
| Outfit Framework standalone 1.2.0 or 1.3.0, or Mod Loader edition 0.4.0 | Choose one edition. Install outfit packs before applying portraits. The Mod Loader edition may need two game starts to show new resources. |
| Play As Outfits 0.4.3 | Run the picker before Accessory Loader. Keep the shared face journal. Of the framework versions supported by Studio, standalone 1.3.0 meets the picker's requirements. |
| Accessory Loader 1.6 | Press **Install** after changing outfits or accessories. Some Play As Outfits variants may stay on the first look, so start with one look per character. |
| clarkkent Russian translation 1.0.3 | Load the roster and reapply Studio after installing or removing the translation. |

With active Outfit Framework slots, Studio writes individual textures to `mods/Scout Portraits`. The framework accepts **64 loose files across all mods**. Studio lists scouts keeping their existing portraits if there is no space left. The recruitment cap is independent of this limit.

A custom outfit can appear as a standard uniform in generated portraits. Standalone player replacements such as Play as Historia 1.0.1 change the models Studio uses for custom scouts and can block portrait updates. Use the replacement's own removal tool before enabling custom appearances.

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

### Working with other mods

[`cap99.py`](Recon%20Squad%20Studio/studio/cap99.py) verifies the installed balance record, changes its recruitment limit and keeps the skill bonus. [`index_layers.py`](Recon%20Squad%20Studio/studio/index_layers.py) checks mod journals against the resource index and verifies the underlying game data in memory. [`portrait_layout.py`](Recon%20Squad%20Studio/studio/portrait_layout.py) chooses between a Mod Loader portrait pack and individual textures for Outfit Framework. [`outfit_adapter.h`](Recon%20Squad%20Studio/source/outfit_adapter.h) identifies supported sub-outfit handlers and calls them when requesting and constructing models.

### Save handling

Studio reads the roster and presets and writes changes to mod files. Preset Exchange edits the appearance data in `00000003.bin`. [`exchange.py`](AOT3%20Preset%20Exchange/exchange/exchange.py) validates each design and checks the written appearance against the imported values. [`savecodec.py`](AOT3%20Preset%20Exchange/exchange/savecodec.py) rebuilds the appearance data while preserving the other slots.

## Compatibility

The tools target the Steam Windows x64 builds listed in the setup guides. ScoutLooks verifies the game build and checks each group of game calls before enabling a feature.

Studio uses eleven spare portrait slots first. Larger sets can reuse textures shared with other saves or recruits added later. Reapply after roster changes. Some DLC accessories and scripted portraits use unsupported assets. The portrait renderer uses a neutral expression and fixed lighting. Shoulder proportions and accessory placement are approximate. Long hair can overlap a cape, and special outfits can fall back to a standard top.

For missing face textures, copy `ScoutLooks.log` from the game folder before restarting AOT3. Each launch starts a new log.

## Building ScoutLooks

The [build guide](Recon%20Squad%20Studio/source/BUILD.txt) covers the Zig 0.13.0 compiler command, plug-in modules and SHA-256 verification. The editors run from the Python files in their respective tool folders.

### SHA-256 for 1.3.4

| File | SHA-256 |
| --- | --- |
| `AOT3-Recon-Squad-Studio-and-Preset-Exchange-1.3.4.zip` | `0d1b91883d34ad017055a1feaf4b985b675df482ee4a5d302ab81b0a05198f5f` |
| `Recon-Squad-Studio-1.3.4.zip` | `20a06fd3ce953ab6b30a2eca3d39411c6c48130e8f89c794846a01620cfba950` |
| `Recon-Squad-Studio-1.3.4-clarkkent-RU-1.0.3.zip` | `6bfbde76a204e95c5c2e12600982f3af3ac672fe4e7b1fd5023f7640bc64446f` |
| `AOT3-Preset-Exchange-1.0.zip` | `0d71f95e776f856c5749c33583ddc44c2ffe007d9b51e06e3f70773b899b6a8e` |
| `ScoutLooks.dll` | `85da011a34f0cb68ab465dffd42b201c54382dfb4f2c7d99481228858926a0af` |
