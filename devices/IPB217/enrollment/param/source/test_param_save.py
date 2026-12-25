"""Synthetic on-host tests of the exact ARM helper instructions."""
import struct,zlib,unittest,hashlib
from build_param_expected import build_file,EXPECTED,SIZE,BLOCK,BACKUP,SSID_OFFSET
from build_cli_patch import build,PATH,OFFSET,OLD,NEW,SIG
from simulate_writable import simulate

def factory():
 b=bytearray(SIZE)
 for o in (0,BACKUP):
  struct.pack_into('<5I',b,o,0xaaaaaaaa,0xbbbbbbbb,0xcccccccc,0xdddddddd,BLOCK)
  struct.pack_into('<I',b,o+20,zlib.crc32(b[o+24:o+BLOCK]))
 return b

def cli_fixture():
 b=bytearray(2089792);struct.pack_into('<9I',b,OFFSET,*OLD)
 for off,val in SIG.items():struct.pack_into('<I',b,off,val)
 return b
class Tests(unittest.TestCase):
 def test_expected(self):
  for ss,pw in [('test AP','password!%abc'),('x'*32,'y'*63),('a','12345678')]:
   orig=factory();f=bytearray(orig);r,w=simulate(build_file(),[ss,pw],{EXPECTED[:-1].decode():f});self.assertEqual((r,w),(1,[(0,BLOCK)]))
   orig[SSID_OFFSET:SSID_OFFSET+256]=ss.encode().ljust(128,b'\0')+pw.encode().ljust(128,b'\0');struct.pack_into('<I',orig,20,zlib.crc32(orig[24:BLOCK]));self.assertEqual(f,orig)
 def test_credential_refusal(self):
  for ss,pw in [('', '12345678'),('x'*33,'12345678'),('a','short'),('a','x'*64),('a\n','12345678'),('é','12345678')]:
   f=factory();orig=bytes(f);r,w=simulate(build_file(),[ss,pw],{EXPECTED[:-1].decode():f});self.assertEqual((r,w),(2,[]));self.assertEqual(f,orig)
 def test_corruption(self):
  for off in (0,0x100,BACKUP,BACKUP+0x100):
   f=factory();f[off]^=1;orig=bytes(f);r,w=simulate(build_file(),['test','12345678'],{EXPECTED[:-1].decode():f});self.assertEqual((r,w),(12,[]));self.assertEqual(f,orig)
 def test_already_provisioned(self):
  for base in (0,BACKUP):
   f=factory();f[base+SSID_OFFSET]=65;struct.pack_into('<I',f,base+20,zlib.crc32(f[base+24:base+BLOCK]));orig=bytes(f);r,w=simulate(build_file(),['test','12345678'],{EXPECTED[:-1].decode():f});self.assertEqual((r,w),(12,[]));self.assertEqual(f,orig)
 def test_cli_patch(self):
  f=cli_fixture();orig=bytes(f);r,w=simulate(build(),[],{PATH[:-1].decode():f});self.assertEqual((r,w),(0,[(OFFSET,36)]));self.assertEqual(f[:OFFSET],orig[:OFFSET]);self.assertEqual(struct.unpack_from('<9I',f,OFFSET),NEW);self.assertEqual(f[OFFSET+36:],orig[OFFSET+36:])
 def test_cli_bad_signatures(self):
  for off in list(SIG)+[OFFSET+4*i for i in range(9)]:
   f=cli_fixture();f[off]^=1;orig=bytes(f);r,w=simulate(build(),[],{PATH[:-1].decode():f});self.assertEqual((r,w),(11,[]));self.assertEqual(f,orig)
 def test_io(self):
  for fail in ('open','seek','read','write'):
   f=factory();before=bytes(f);r,w=simulate(build_file(),['test','12345678'],{EXPECTED[:-1].decode():f},fail);self.assertIn(r,(10,13,14));self.assertTrue(all(n==0 for _,n in w));self.assertEqual(f,before)
   f=cli_fixture();before=bytes(f);r,w=simulate(build(),[],{PATH[:-1].decode():f},fail);self.assertIn(r,(10,13,14));self.assertTrue(all(n==0 for _,n in w));self.assertEqual(f,before)
if __name__=='__main__':unittest.main(verbosity=2)
