# AOT3 Recon Squad Studio and Preset Exchange 1.0

Source for review of the Windows x64 release by BlasekunAqua.

The two project directories contain the original 25 text files from the release. The compiled ScoutLooks.dll is omitted. The suite uses ScoutLooks plug-in build 0.3.5. Its version appears in ScoutLooks.log.

## Build the native plug-in

Install Zig 0.13.0 and make sure zig is on PATH. Open a terminal in `Recon Squad Studio/source` and run

```text
zig cc -target x86_64-windows-gnu -O2 -Wall -Wextra -Werror -fno-strict-aliasing -s -shared scouts.c lookup.S -o ScoutLooks.dll -lbcrypt -lkernel32
```

This produces ScoutLooks.dll in the source directory. The distributed binary lives in `Recon Squad Studio/studio`. See `Recon Squad Studio/source/BUILD.txt` for the release digest check and build notes. A local rebuild may have a different hash.

## Review the editors

Both editors run directly from their Python source through the Windows command launchers. The full AOT3 Mod Loader download supplies the runtime separately.

- `Recon Squad Studio/studio` reads the roster and saved looks. Applying a change writes mod files. The optional recruitment cap archive is generated from local game data.
- `Recon Squad Studio/source` contains the plug-in source. Mod Loader loads the DLL into the game to change how recruits render. It writes local diagnostics to ScoutLooks.log.
- `AOT3 Preset Exchange/exchange` exports individual appearances and imports them into a numbered full-game preset slot after backing up the appearance file. The Steam demo supports export only.

## Reference hashes

- Release ZIP SHA-256 `2fcff0f23f766f4b6cce9ac2c4495b54a224d328baf13df8b8f246006d1f2242`
- Distributed ScoutLooks.dll SHA-256 `e0d822a70b41ff41d6d7309361ccb5bff04b2ee122c86fe06346a421fc67f7a1`

## Independent releases:
Included are the same mods as separate zip files:
AOT3-Preset-Exchange-0.1.3-beta.zip
Recon-Squad-Studio-0.3.5-beta.zip
