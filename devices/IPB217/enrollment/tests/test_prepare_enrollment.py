"""Host-only tests of the new two-stage wrapper. All fixture data are fictional."""
import hashlib
from pathlib import Path
import struct
import tempfile
import sys
import zlib

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'enrollment'))
sys.path.insert(0, str(ROOT/'enrollment/sdk/tests'))
from prepare_enrollment import generate, Refused, PARAM_FILES
from test_sdk import synthetic
from prepare_dryrun import GEOMETRY

def fixture(backup):
    backup.mkdir()
    for num, size, name in GEOMETRY:
        (backup/f'mtd{num}_{name}.bin').write_bytes(bytes(size))
    param = bytearray(0x20000)
    for offset in (0, 0x5000):
        struct.pack_into('<5I',param,offset,0xaaaaaaaa,0xbbbbbbbb,0xcccccccc,0xdddddddd,0x4000)
        struct.pack_into('<I',param,offset+20,zlib.crc32(param[offset+24:offset+0x4000]))
    (backup/'mtd7_PARAM.bin').write_bytes(param)
    db,key=synthetic()
    for name in ('tuya_user.db','tuya_user.db_bak'):
        (backup/name).write_bytes(db)
    (backup/'tuya_enckey.db').write_bytes(key)
    (backup/'backup.complete').write_text('Synthetic backup only.\n')

def hashes(files):
    return {p.name:hashlib.sha256(p.read_bytes()).digest() for p in files}

def refused(backup,wifi,output,tag):
    try:
        generate(backup,wifi,output)
    except Refused as e:
        assert str(e)==tag,(str(e),tag)
    else:
        raise AssertionError('Expected refusal '+tag)

def main():
    # Keep generated fixture directories outside the repository by design.
    with tempfile.TemporaryDirectory(dir=ROOT.parent) as tmp:
        t=Path(tmp);b=t/'factory';w=t/'wifi.txt';o=t/'output'
        fixture(b)
        w.write_bytes(b'ExampleAP\r\nFictionalPass123\r\n')
        before=hashes(b.iterdir())
        generate(b,w,o)
        p,s=o/'01-param-sd',o/'02-sdk-sd'
        assert (p/'wifi.txt').read_bytes()==(s/'wifi.txt').read_bytes()==b'ExampleAP\nFictionalPass123\n'
        assert {str(f.relative_to(p)) for f in p.rglob('*') if f.is_file()}==set(PARAM_FILES)|{'wifi.txt'}
        assert (p/'test_shell/diagnostic.sh').read_bytes()==(ROOT/'enrollment/param/SD/test_shell/diagnostic.sh').read_bytes()
        assert {str(f.relative_to(s)) for f in s.rglob('*') if f.is_file()}=={
            'wifi.txt','sdk-test.enabled','test_shell/diagnostic.sh',
            'provision_probe/ipb217_ram_match_arm','provision_probe/ipb217_ram_state_arm',
            'provision_probe/ipb217_sdk_commit_backup_arm','provision_probe/ipb217_sdk_commit_primary_arm',
            'provision_probe/ipb217_sdk_db_dryrun_arm'}
        sh=(s/'test_shell/diagnostic.sh').read_text()
        assert '__PRIVATE_' not in sh
        for f in [s/'wifi.txt',*list((s/'provision_probe').iterdir())]:
            assert hashlib.md5(f.read_bytes()).hexdigest() in sh
        assert hashes(b.iterdir())==before
        refused(b,w,o,'OUTPUT_EXISTS_OR_PARENT_MISSING')
        refused(b,w,ROOT/'should-not-create-private-output','PRIVATE_INPUTS_AND_OUTPUT_MUST_BE_OUTSIDE_REPO')
        assert not (ROOT/'should-not-create-private-output').exists()
        for content,tag in [(b'ExampleAP\nshort\n','WLAN_LENGTH_REFUSED'),
                            (b'ExampleAP\npassword123\nextra\n','WIFI_TWO_LINES_REQUIRED'),
                            (b'REPLACE_WITH_YOUR_SSID\npassword123\n','WIFI_PLACEHOLDER_REFUSED'),
                            (b'x'*32+b'\n'+b'y'*63+b'\n','WSM_CANDIDATE_CAPACITY_REFUSED')]:
            w.write_bytes(content)
            refused(b,w,t/'refused',tag)
            assert not (t/'refused').exists()
        w.write_bytes(b'ExampleAP\nFictionalPass123\n')
        (b/'backup.complete').unlink()
        refused(b,w,t/'missing-marker','BACKUP_COMPLETE_MARKER_MISSING')
        assert not (t/'missing-marker').exists()
        (b/'backup.complete').write_text('Synthetic backup only.\n')
        (b/'tuya_user.db_bak').write_bytes(bytes(30560))
        refused(b,w,t/'different-backup','SDK_FACTORY_DB_COPIES_NOT_IDENTICAL')
        assert not (t/'different-backup').exists()
    print('PASS: wrapper preparation, LF normalization, identical credentials, input immutability, private-path and eight refusal checks.')

if __name__=='__main__':
    main()
