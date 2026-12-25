"""Generate a private, device-specific SDK test SD folder, offline."""
import argparse,hashlib,shutil,struct,sys
from pathlib import Path
from prepare_dryrun import (Cipher,require,Refused,checked_file,inspect_db,verify_factory,
    db_candidate,inspect_param,check_creds,private_write,GEOMETRY,DB_SIZE,DB_NAMES)
from build_sdk_db_dynamic import build_dynamic
from build_sdk_db_commit import build_commit
from build_ram_match import build_match

def prepare(backup,wifi,output):
    require(Cipher is not None,'PYTHON_CRYPTOGRAPHY_REQUIRED')
    require((backup/'backup.complete').is_file(),'BACKUP_COMPLETE_MARKER_MISSING')
    for num,size,name in GEOMETRY:
        f=backup/f'mtd{num}_{name}.bin'
        require(f.is_file() and not f.is_symlink() and f.stat().st_size==size,'PARTITION_BACKUP_INCOMPLETE')
    inspect_param(checked_file(backup/'mtd7_PARAM.bin',0x20000))
    key=checked_file(backup/'tuya_enckey.db',16)
    db=checked_file(backup/DB_NAMES[0],DB_SIZE)
    require(db==checked_file(backup/DB_NAMES[1],DB_SIZE),'SDK_FACTORY_DB_COPIES_NOT_IDENTICAL')
    obj,_,layout=inspect_db(db,key);verify_factory(obj)
    require(layout==(0x90,260,0x71d4,192,308) and struct.unpack_from('<I',db,24)[0]==5,'SDK_REFERENCE_LAYOUT_REFUSED')
    require(wifi.is_file() and wifi.stat().st_size<=1000,'WIFI_FILE_REFUSED')
    lines=wifi.read_bytes().decode('ascii').splitlines()
    require(len(lines)==2,'WIFI_TWO_LINES_REQUIRED')
    ssid,password=check_creds(*lines)
    require(b'REPLACE_WITH' not in ssid+password,'WIFI_PLACEHOLDER_REFUSED')
    config=ssid+b'\n'+password+b'\n'
    new,n,cap=db_candidate(db,key,ssid,password)
    require(n<=256,'WSM_CANDIDATE_CAPACITY_REFUSED')
    patches=[(0,db[:12],new[:12]),(0xbc,db[0xbc:0xc4],new[0xbc:0xc4]),(0x71d4,db[0x71d4:0x71d4+n],new[0x71d4:0x71d4+n])]
    helpers={
      'ipb217_sdk_db_dryrun_arm':build_dynamic(db,patches),
      'ipb217_sdk_commit_backup_arm':build_commit(db,patches,DB_NAMES[1]),
      'ipb217_sdk_commit_primary_arm':build_commit(db,patches,DB_NAMES[0]),
      'ipb217_ram_match_arm':build_match(),
    }
    template=Path(__file__).resolve().parents[1]/'SD_TEMPLATE'
    shell=(template/'test_shell/diagnostic.sh').read_text()
    md5=lambda b:hashlib.md5(b).hexdigest()
    substitutions={
      'DRYRUN_KEY':md5(key),'DRYRUN_HELPER':md5(helpers['ipb217_sdk_db_dryrun_arm']),
      'COMMIT_BACKUP':md5(helpers['ipb217_sdk_commit_backup_arm']),
      'COMMIT_PRIMARY':md5(helpers['ipb217_sdk_commit_primary_arm']),
      'RAM_MATCH':md5(helpers['ipb217_ram_match_arm']),'WIFI':md5(config),
    }
    for tag,value in substitutions.items():
        marker='__PRIVATE_'+tag+'_MD5__'
        require(shell.count(marker)==1,'SD_TEMPLATE_REFUSED')
        shell=shell.replace(marker,value)
    require('__PRIVATE_' not in shell,'SD_TEMPLATE_REFUSED')
    require(not output.exists() and output.parent.is_dir(),'OUTPUT_EXISTS_OR_PARENT_MISSING')
    output.mkdir(mode=0o700)
    try:
        (output/'test_shell').mkdir();(output/'provision_probe').mkdir()
        read_helper=template/'provision_probe/ipb217_ram_state_arm'
        require(md5(read_helper.read_bytes())=='b976ad18e628b71cbde66dc4cc316c47','RAM_PROBE_TEMPLATE_REFUSED')
        helpers[read_helper.name]=read_helper.read_bytes()
        for name,data in helpers.items():
            f=output/'provision_probe'/name;private_write(f,data);f.chmod(0o700)
        private_write(output/'test_shell/diagnostic.sh',shell.encode('ascii'))
        private_write(output/'wifi.txt',config)
        # Enable only after all of the files are generated.
        private_write(output/'sdk-test.enabled',b'IPB217 v0.4 local SDK direct-mode one-shot test\n')
    except BaseException:
        shutil.rmtree(output);raise
    print('FACTORY_BACKUP_AND_WSM_VALID=1')
    print('CANDIDATE_NC_TYPE=6 CANDIDATE_FITS=1')
    print('PRIVATE_SD_FOLDER_PREPARED=1')
    print('Use the generated folder contents, not SD_TEMPLATE. Keep generated files private.')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('backup',type=Path);parser.add_argument('--wifi',required=True,type=Path);parser.add_argument('--out',required=True,type=Path)
    a=parser.parse_args()
    try:prepare(a.backup.resolve(),a.wifi.resolve(),a.out.resolve());return 0
    except Refused as e:print('REFUSED='+str(e));return 1
    except (OSError,ValueError,TypeError,KeyError,struct.error,AssertionError):print('REFUSED=LOCAL_IO_OR_FORMAT_ERROR');return 1
if __name__=='__main__':raise SystemExit(main())
