from build_db_probe import build_db
from simulator import simulate
import struct,zlib

def fixture(key=True):
 count=int(key);b=bytearray(0x8000);struct.pack_into('<7I',b,4,2,5,0x701c,0x55aa55aa,512,count,0)
 if key:
  b[32:39]=b'gw_wsm\0';p=0x1000;payload=b'synthetic-data!!';assert len(payload)==16;b[p:p+16]=payload;struct.pack_into('<5I',b,32+36,260,p,16,zlib.crc32(payload),1)
 struct.pack_into('<I',b,0,zlib.crc32(b[4:28+56*count]));return b

def run(b,expect,rc=0,fail=None):
 old=bytes(b);r,out,w=simulate(build_db(),['db'],{'db':b},fail);assert r==rc,(r,rc,out);assert bytes(b)==old and not w and b'synthetic' not in out
 if expect is not None:assert out==expect,(out,expect)
run(fixture(),b'DB_HEADER_CRC_VALID=00000001\nGW_WSM_PRESENT=00000001\nGW_WSM_ENTRY_AND_CIPHERTEXT_CRC_VALID=00000001\n')
run(fixture(False),b'DB_HEADER_CRC_VALID=00000001\nGW_WSM_PRESENT=00000000\n')
for off in (0,4,12,16,20,24,32+44,0x1000):
 b=fixture();b[off]^=1;run(b,b'',12)
for test,rc in [('open',10),('seek',13),('read',13),('write',14)]:run(fixture(),None,rc,fail=test)
print('PASS: database header, aligned gw_wsm, bounds, ciphertext CRC, absent record, corruption and I/O tests. No key or plaintext read or printed.')
