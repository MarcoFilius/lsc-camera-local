# Project ARM helper source

All small executable helpers used in the ordinary integration SD are project-created, not stock firmware. The thirteen IPC271 helper ELFs can be reproduced byte-for-byte from these builders (including the public example speaker receiver), using the explicit project-licensed IPB217 compiled reference inputs for the stream/speaker and read-status derivatives. The two AV/speaker compiled reference ELFs are byte-identical to the existing MIT IPB217 repository equivalents. The C sources are included; the original cross-compiler/linker invocation for those legacy references is not reconstructed. Do not claim a fully reproducible compiler-level build.

Run: python source/rebuild_helpers.py (from this device package, disposable temporary rebuild). No hardware is accessed. Do not run ARM helpers on the PC or unsupported firmware.
