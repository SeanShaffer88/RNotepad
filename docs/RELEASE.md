# Release checklist

- Build the **normal** x64 Release target using the README's instructions.
  Do not distribute an isolated test build. Verify that the portable binary
  does not import VCRUNTIME or depend on the VC Redistributable.
- Package the executable, PORTABLE.txt, and LICENSE.txt:

      pwsh -NoProfile -File tools/package-portable.ps1 -Version 1.0.0 -Executable build/notepad.exe -OutputDirectory release-bin

  This creates a portable ZIP and SHA256SUMS.txt in a new directory. It
  refuses to overwrite an existing directory.
- Verify the PE machine type is x64 and the checksum matches the finished
  ZIP. Extract that exact ZIP in a disposable Windows 11 x64 profile or VM.
  Launch the extracted notepad.exe and verify the recovery workflows in
  tests/windows_session_smoke.py. The production guest option takes the
  expected SHA-256 of the executable and touches settings only inside a
  disposable VirtualBox guest. Revert the guest once the evidence is saved.
- Record the exact commit, source tree, ZIP and executable hashes, test
  coverage, and checks that were not run. Compare the candidate and merged
  source tree before tagging. Check that the version is not already tagged
  and the release does not exist.
- Release the verified portable ZIP and checksum. Keep the source for the
  matching tag publicly downloadable. Download the public ZIP and checksum,
  and compare the download with the tested package before reporting success.

A forced process stop is not a power-loss or forced OS shutdown test.
No installer, package manager, or older Windows build is supplied.
