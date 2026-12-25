# Project-created ARM helper source

This folder does not contain any vendor app_boot/app_media executable,
kernel module, proprietary filesystem or complete firmware dump. The
small ARM ELFs in template/SD are project-created helpers, not camera
firmware. This folder contains the C sources and Python builders that
were available from the development workspace.

- extractor.c: AV extractor with fragment and record queue logic.
- receiver.c: base speaker UDP receiver C source, sample IP adjusted
  for the anonymized template.
- read_status.c: original small, read-only fixed-size ARM probe.
- read_status_arm.v233: compiled project probe used as byte-exact input
  to later generated read-only probes (not a vendor binary).
- build_probes.py and build_state_probes.py: fixed-address read-only
  boot/ring/state probe generation.
- build_hold.py and build_pref.py: guarded V30 RAM timeout helper and
  read-only monitor prefilter.
- build_battery.py: voltage/status cache reader; build_pir.py:
  native PIR byte reader; build_pir_set.py: six guarded transitions.
- build_visual.py and build_osd.py: visual observer and native loopback
  OSD request; shared ARM assembler reference.

Run `python source/rebuild_helpers.py` from the repository to build in
a temporary directory and compare generated helpers byte-for-byte with
the supplied SD binaries. It does not touch the real template or card.
The 19 generated/derived helpers match. The two AV extractor and two
speaker receiver binaries are legacy compiled artifacts from the validated
development build; the available C sources are included, but their exact
original ARM compiler/linker invocation is not reconstructed. This is not
a fully reproducible binary build for those four artifacts. The V30
variants change only the original helper duration constants. configure.py
validates the two precompiled receiver fingerprints/instructions and
changes only the four immediate IPv4 comparisons, leaving duration,
packet bounds, loopback destination and the rest of the executable intact.

No ARM toolchain is needed to install the supplied binaries. Do not run
these helper executables on a PC or on another firmware; their fixed
memory offsets and Linux ARM ABI are device-specific. Run Python builders
in a disposable local directory as above. The C source uses direct Linux
syscalls, no vendor libraries or source. A future reproducible toolchain
should pin compiler, ARM CPU/ABI flags, linker layout and exact build checks.

The optional local enrollment helper generators, staged SD scripts and
synthetic tests are in [enrollment/](../enrollment/README.md). No stock
firmware, real device key or private generated enrollment payload is included.
