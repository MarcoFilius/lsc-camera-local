# IPC271 cloudless enrollment — SOURCE ONLY / NOT INSTALLABLE

On the reference solar camera, native WLAN credentials persisted in PARAM and both SDK WLAN records. Setting the native direct-network mode (nc_tp 6 instead of 2) subsequently allowed cold-boot association without enrollment SD; silent operation and PIR wake behavior were observed. This was performed using the unit's own private data, not a generic public installer.

These are selected sanitized historical Python source and generic MIT project helper inputs from the three earlier investigations. They are retained for review, not instructions to deploy. No private database, original device encryption key, exact credential file, generated commit ARM payload, flash dump, vendor executable or recovery/attempt marker is supplied. The per-device historical builder entry points are intentionally not runnable from a clean checkout: they expect private inputs from the earlier work. Do not loosen guards, fabricate missing state, or copy a different unit's database. The source-only directory is excluded from the downloadable IPC271 integration device package.

The included test_synthetic_sdk.py uses entirely invented fixture records, an artificial test key and example credentials, not private records. Its supporting mock simulators are included. Run it only on a PC with cryptography installed:

    cd IPC271-cloudless-sdk-direct-v1.5/source
    python test_synthetic_sdk.py

A safe public factory-state workflow needs the same per-unit capture, validation, isolated preparation and verification model used in the IPB217 package, followed by separate reference-hardware validation. Until then, only already-LAN-connected IPC271s are supported in the public beta. The historical numerical firmware signatures and fixed offsets are not a general claim for other models.
