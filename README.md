# ![](img/notepad-32x32.png) RNotepad (NotepadDark fork)

This fork adds a dark editor, Ctrl+mouse-wheel text zoom, and session recovery to
[Independent ReactOS Notepad](https://github.com/katahiromz/RNotepad).

![(The screenshot)](img/screenshot.gif)

The fork's downloadable build targets **Windows 11 x64**. It is free and open source.

## Run the portable build

1. Download the x64 ZIP and checksum file from [Releases](https://github.com/SeanShaffer88/RNotepad/releases).
2. Extract the entire ZIP to a folder you can write to, and launch its notepad.exe.
   No installer or file association changes are required. The build is unsigned.
3. Back up your recovery files before replacing a previous copy. Do not share
   a writable program folder with other users if your documents are private.

If you use PowerShell, compare the ZIP hash with the release checksum:

    Get-FileHash .\RNotepad-1.0.0-win-x64.zip -Algorithm SHA256

“Portable” means there is no installer. This build still uses the original
Win32 settings key and Windows Recent Documents. It is not zero-footprint.

<p align=center>
  <a href="https://reactos.org/">
    <img alt="ReactOS" src="img/reactos-225x54.png">
  </a>
</p>

<p align=center>
  <a href="https://reactos.org/donate/">
    <img alt="Donate" src="https://img.shields.io/badge/%24-donate-E44E4A.svg">
  </a>
  <a href="https://twitter.com/reactos">
    <img alt="Follow on Twitter" src="https://img.shields.io/twitter/follow/reactos.svg?style=social&label=Follow%20%40reactos">
  </a>
</p>

## Main code contributors

- Copyright ReactOS Development Team
- Copyright 1997,98,99 Marcel Baur (mbaur@g26.ethz.ch)
- Copyright 2000 Mike McCormack (Mike_McCormack@looksmart.com.au)
- Copyright 2002 Andriy Palamarchuk
- Copyright 2002 Sylvain Petreolle (spetreolle@yahoo.fr)
- Copyright 2019-2023 Katayama Hirofumi MZ (katayama.hirofumi.mz@gmail.com)
- and more!

## Translators

- Copyright 2011 Petru Dimitriu (petrimetri@gmail.com)
- Copyright 2011-2019 Ștefan Fulea (stefan.fulea@mail.com)
- Copyright 2012 Arda Tanrıkulu (ardatan) (ardatanrikulu [at] gmail [dot] com)
- Copyright 2013-2016, 2018-2019 Erdem Ersoy (eersoy93) (erdemersoy [at] erdemersoy [dot] net)
- Copyright 2015 Alvin Wong (alvinhochun@gmail.com)
- Copyright 2016 Henry Tang Ih (henrytang2@hotmail.com)
- Copyright 2018 Arnav Bhatt (arnavbhatt2004@gmail.com)
- Copyright 2018, 2022 Luke Luo (njlyf2011@hotmail.com)
- Copyright 2021 Chan Chilung (eason066@gmail.com)
- Copyright 2021-2022 Wu Haotian (rigoligo03@gmail.com)
- Copyright 2022 Andrej Bartulin (andrej.bartulinvr@gmail.com)
- Copyright 2023 Andrei Miloiu (miloiuandrei@gmail.com)
- Copyright Ardit Dani (Ard1t) (ardit.dani@gmail.com)
- Copyright Catalin Gabriel Draghita (jeffbox12)
- Copyright Ismael Ferreras Morezuelas (Swyter)
- Copyright Joann Mõndresku (joannmondresku at gmail dot com)
- Copyright Mário Kačmár /Mario Kacmar/ aka Kario (kario@szm.sk)
- and more!

## Build from source

Use an x64 Visual Studio developer shell with MSVC, Windows SDK, CMake
3.16 or later, and Ninja:

    cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
    cmake --build build

The Windows Release executable is build/notepad.exe. See
[the release checklist](docs/RELEASE.md) for package layout and release checks.

## License

- LGPL 2.1 and later

### Session recovery (NotepadDark fork)

- Close normally to reopen the primary window's current document, including
  unsaved text, its path, selection, encoding, and line-ending choice. A timed
  checkpoint also runs about 500 ms after the first edit since the last
  checkpoint. Closing requests a fresh checkpoint.
- **New** and **Open** save displaced edits as separate UTF-8 text drafts.
  **File > Open recovery folder** shows those drafts. Open the draft and use
  **Save As** to recover it under the name you want. The actual document is
  unchanged unless you explicitly save it. A draft does not keep the original
  filename, selection, or on-disk encoding.
- The first window owns the session. Additional windows save their unsaved
  text as independent drafts in the same recovery folder; they do not
  overwrite the first window's session or reopen automatically.
- Recovery lives next to the executable when that directory is writable,
  otherwise under %APPDATA%\NotepadDark. A damaged session is left untouched
  and new edits go to drafts instead. Drafts are not removed automatically.
  Recovery is local plain text, not encrypted; remove drafts you no longer
  need, and do not use it for sensitive notes on a shared profile or drive.
- A failed draft write keeps the current document open. If a crash happens
  before a checkpoint succeeds, edits since the previous checkpoint may be
  lost. The 64 MiB snapshot limit, storage problems, forced shutdown and
  power loss can also prevent recovery. Recovery is not a backup.

### Test the recovery candidate

Build a **separate** Windows x64 configuration with
`-DRNOTEPAD_ISOLATED=ON`. This configuration omits the real registry and
Recent Documents integration and uses only the executable's directory for
its session. Do not distribute it as a normal build. Run:

```powershell
python tests/windows_session_smoke.py build-test/notepad.exe --work-dir C:/Temp/RNotepad-Session-Evidence
```

The test uses invented documents, a new Windows desktop and copied test
executables. It exercises Win32 editor messages, New, File > Open and command-line Open,
Close, reopen, process kill, concurrent windows, blocked writes, corrupt
sessions, and version-1 compatibility. It leaves its scratch evidence in
the requested folder. It does not simulate power loss, failed hardware,
forced OS shutdown, or mouse/keyboard accessibility.
