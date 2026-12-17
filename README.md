# hashy
Downloaded an installer and the website lists a checksum? hashy hashes the file in the background and tells you whether the two agree.

**In short:** pick a file, get MD5, SHA-1, SHA-256 and SHA-512 together, paste the published value, read MATCH or DIFFERENT.

## Launching

```
python3 app.py
```

From a release, save `hashy.pyz` from the Releases page and execute `python3 hashy.pyz`.

Needs Python 3.8 or newer, plus tkinter. Python for Windows and macOS from python.org has it; on a Debian or Ubuntu machine try `sudo apt install python3-tk`. The hashing itself is Python's standard `hashlib`, so there is nothing else to install.

## Checking a download, step by step

1. Press Browse and select the file, or press Ctrl+O.
2. A progress bar fills while the checksums are calculated. The status line counts the megabytes read so far.
3. When it says Done, four rows are filled in, one for each algorithm.
4. Copy the checksum from the download page. Click Paste next to the Expected hash box, or paste into the box yourself.
5. The label beside the box turns green with MATCH, or red with DIFFERENT.

If it says DIFFERENT, do not install the file. Download it again from the official source, and check that you copied the checksum for the right file and the right version.

## Which algorithm does it compare against?

You never have to say. The expected text is cleaned up and its length decides:

| Hex characters | Treated as |
| --- | --- |
| 32 | MD5 |
| 40 | SHA-1 |
| 64 | SHA-256 |
| 128 | SHA-512 |

Any other length gets an amber "Not a valid hash length" label. Case does not matter, and neither does whitespace around the value.

You can paste the whole line from a checksum file, such as `9f86d0...0a08  setup.exe`, or a labelled value like `sha256: 9f86d0...`. hashy picks out the first token that looks like a hex digest of a known length and ignores the rest. The file name in that line is not compared with the file you chose.

## Why background hashing matters

A 4 GB disc image takes a while to read. If the work happened inside the button handler, the window would freeze and your operating system might call it "not responding". hashy does the reading in a worker thread, in one-megabyte pieces, and feeds all four algorithms from the same pass. The window stays live, the progress bar moves, and Cancel stops the job at the next chunk. Escape does the same.

Reading once for all four algorithms means a big file costs a single trip through the disc rather than four.

## Reading the result

A digest is a fixed-length fingerprint written in hexadecimal. Change one byte of the input and the fingerprint changes completely, which is why two files with equal digests can be treated as identical for practical purposes. The Copy button beside each row places that row on the clipboard in lowercase, the form most download pages use.

The Expected box is deliberately forgiving about format but strict about content: one wrong character anywhere gives DIFFERENT, and hashy does not hint at how close the two values are.

## History

Each completed run adds a line to the table at the bottom: file name, date and time, size and SHA-256. The newest is on top, and it keeps thirty. It is a handy way to see what you checked yesterday, though it does not re-verify anything.

The list lives in `history.json` under `~/.config/hashy/` on Linux and macOS, or under `%APPDATA%\hashy` on Windows. Delete the file to wipe it. File contents are never stored, just paths and a checksum.

## Shortcuts

| Keys | Effect |
| --- | --- |
| Ctrl+O | Browse for a file |
| Esc | Cancel the running job |

## Other uses

- **Confirming a copy.** Hash the original and the copy on different drives or machines, then paste one result into the Expected box while the other file is loaded. Identical bytes give MATCH.
- **Spotting silent corruption.** A backup that fails to match its recorded checksum has changed somewhere, even if it still opens.
- **Quick fingerprints.** The SHA-256 column in the history works as a short identity for a file you want to recognise later.

## What hashy does not do

- **No drag and drop.** Tk has no portable way to accept dropped files, so the Browse button is the way in.
- **No folders.** One file at a time.
- **No signatures.** A matching hash shows the file equals what the publisher listed. It does not prove the publisher is honest, so a checksum copied from the same page as a tampered download protects little. Prefer checksums obtained over a separate channel.
- **No HMAC, no keyed hashes, no SHA-3, no BLAKE2.**
- **MD5 and SHA-1 are broken for security purposes.** They are included because many sites still publish them; use them to catch corruption, not attacks.
- **History entries cannot be removed one by one** and clicking one does nothing.
- **Hashing one file at a time.** Starting a second while the first runs is refused with a message.

## FAQ

**It says the file cannot be read.** Probably a permissions problem, or the file moved. The status bar prints the operating system's own message.

**Is the speed good?** Pure Python reads the file but `hashlib` does the maths in compiled code, so speed is limited mostly by your disk. Hashing all four at once is slower than one, though by a modest factor, especially for SHA-512.

**Does my file go anywhere?** No. Nothing leaves your machine.

## Possible additions

- A verify-against-file option that parses `SHA256SUMS` lists
- Removing individual history rows
- Hashing a whole folder

## Licence

MIT. The licence file is supplied separately from this document.
