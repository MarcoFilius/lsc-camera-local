"""One offline PC preparation of both physically verified IPB217 enrollment SD stages.

Run only for your own matching factory-reset device. Never upload the generated
folders or backups. This program never connects to or writes a doorbell.
"""
import argparse
from pathlib import Path
import shutil
import sys
import struct
import hashlib

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE / 'sdk' / 'PC'))
from prepare_sdk import prepare as prepare_sdk
from prepare_dryrun import Refused, require, check_creds, private_write, inspect_param, checked_file

PARAM_FILES = {
    'test_shell/diagnostic.sh': 'SCRIPT',
    'param-test.enabled': 'MARKER',
    'provision_probe/ipb217_ram_state_arm': 'b976ad18e628b71cbde66dc4cc316c47',
    'provision_probe/ipb217_param_state_arm': '78b153de4cfe9a035eb03fba4cadb77f',
    'provision_probe/ipb217_param_expected_arm': '11b1b472dc85b495ab0d268d0c8602f5',
    'provision_probe/ipb217_param_cli_patch_arm': '0aadd80ce4e752501eca7e57c568c6d3',
}

def within(path, root):
    return path == root or root in path.parents

def generate(backup: Path, wifi: Path, output: Path):
    backup, wifi, output = (p.resolve() for p in (backup, wifi, output))
    require(not within(output, REPO) and not within(wifi, REPO) and not within(backup, REPO)
            and not within(backup, output)
            and not within(output, backup) and not within(wifi, output),
            'PRIVATE_INPUTS_AND_OUTPUT_MUST_BE_OUTSIDE_REPO')
    require(not output.exists() and output.parent.is_dir(), 'OUTPUT_EXISTS_OR_PARENT_MISSING')
    require(wifi.is_file() and wifi.stat().st_size <= 1000, 'WIFI_FILE_REFUSED')
    lines = wifi.read_bytes().decode('ascii').splitlines()
    require(len(lines) == 2, 'WIFI_TWO_LINES_REQUIRED')
    ssid, password = check_creds(*lines)
    require(b'REPLACE_WITH' not in ssid + password, 'WIFI_PLACEHOLDER_REFUSED')
    require((len(ssid)+2)//3 + (len(password)+2)//3 <= 17, 'WSM_CANDIDATE_CAPACITY_REFUSED')
    param = checked_file(backup/'mtd7_PARAM.bin', 0x20000)
    inspect_param(param)
    require(param[:0x4000] == param[0x5000:0x9000], 'FACTORY_PARAM_COPIES_NOT_IDENTICAL')
    # Preflight the public param files before creating any private output.
    source = HERE / 'param' / 'SD'
    data = {}
    for name, fingerprint in PARAM_FILES.items():
        p = source / name
        require(p.is_file() and not p.is_symlink(), 'PARAM_TEMPLATE_REFUSED')
        b = p.read_bytes()
        if fingerprint not in ('SCRIPT', 'MARKER'):
            require(hashlib.md5(b).hexdigest() == fingerprint, 'PARAM_HELPER_REFUSED')
        data[name] = b
    output.mkdir(mode=0o700)
    try:
        # The original tested SDK preparer checks full backup coverage, key,
        # encrypted record and layout, and generates the device-specific payload.
        # It also canonicalizes wifi.txt to two LF-terminated ASCII lines.
        sdk = output/'02-sdk-sd'
        prepare_sdk(backup, wifi, sdk)
        config = (sdk/'wifi.txt').read_bytes()
        require(config == ssid+b'\n'+password+b'\n', 'WIFI_FILE_CHANGED_DURING_PREPARATION')
        target = output/'01-param-sd'
        target.mkdir(mode=0o700)
        for name, b in data.items():
            f = target/name
            f.parent.mkdir(parents=True, exist_ok=True)
            private_write(f, b)
            if name.startswith('provision_probe/'):
                f.chmod(0o700)
        private_write(target/'wifi.txt', config)
        private_write(output/'PRIVATE-DO-NOT-PUBLISH.txt',
                      b'Contains private device-specific encrypted record data and WLAN credentials.\n'
                      b'Use numbered SD stages separately. Do not copy both together.\n')
    except BaseException:
        # Only the fresh output we created is removed; inputs are untouched.
        shutil.rmtree(output)
        raise
    print('ENROLLMENT_SD_FOLDERS_PREPARED=1')
    print('Run 01-param-sd first; after a verified save, run 02-sdk-sd.')
    print('Neither folder belongs on GitHub.')

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('backup', type=Path, help='Private factory-state backup directory')
    p.add_argument('--wifi', type=Path, required=True, help='Private two-line wifi.txt outside the repository')
    p.add_argument('--out', type=Path, required=True, help='New output directory outside the repository')
    args = p.parse_args()
    try:
        generate(args.backup, args.wifi, args.out)
        return 0
    except Refused as e:
        print('REFUSED='+str(e))
        return 1
    except (OSError, ValueError, TypeError, KeyError, struct.error, AssertionError):
        print('REFUSED=LOCAL_IO_OR_FORMAT_ERROR')
        return 1
    except (KeyboardInterrupt, EOFError):
        print('REFUSED=CANCELLED')
        return 1

if __name__ == '__main__':
    raise SystemExit(main())
