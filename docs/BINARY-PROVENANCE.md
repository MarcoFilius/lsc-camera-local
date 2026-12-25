# Public binary provenance

The only distributed binary files themselves are project-authored small ARM helpers and one generated tone. The exact path, type and SHA-256 of every such file is in [PUBLIC_BINARIES.json](../PUBLIC_BINARIES.json), and every public file is checked by [PUBLIC_FILES.sha256](../PUBLIC_FILES.sha256). The allowlist does not include stock firmware. A binary reference called .original below refers to an earlier **project helper**, not an original vendor executable.

| Files | Origin and source |
| --- | --- |
| IPB217 template/SD ARM helpers | Existing MIT project SD program, with sources and bytecode builders in devices/IPB217/source. 19 generated/derived helpers reproduced using rebuild_helpers.py; older compiled C helpers retained as known project reference binaries. |
| IPB217 enrollment/param and SDK template helpers | Project-generated guarded state, RAM and parameter helpers, builders in enrollment/param/source and enrollment/sdk/PC. No per-unit generated SDK data helper ships. |
| IPC271 SD/provision_probe helpers | Project-generated integration helpers, source and builders in devices/IPC271/source. 13/13 reproduced, including checked network-profile speaker receiver. |
| read_status_arm.v233 (including research copies), stream_v30_arm.original, receiver_v30_arm.original | Known project-generated MIT reference helpers from the earlier IPB217 project. C sources read_status.c, extractor.c and receiver.c in device source directories. Full historical compiler invocation was unavailable for byte-identical rebuild of compiled C references. |
| lsc_camera_bridge/doorbell/test.alaw | Synthetic short tone, no captured audio. |

Native firmware checks compare known MD5 fingerprints of executable files on the **owner's camera**; those hash strings are not the executable contents. Original flash, proprietary executables, private recovery images, credentials, generated encrypted database contents and device identity are deliberately excluded.

Do not copy anything from a live SD or from a manufacturer's firmware dump into this repository. For changes, review the exact new file and its provenance before updating either manifest.
