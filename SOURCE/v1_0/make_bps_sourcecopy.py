#!/usr/bin/env python3
"""Create copyright-conscious BPS: copied original tiles use SourceCopy actions.

TargetRead contains only modified/new data. A successful reconstruction test ensures
source-copy offsets are not based on presumed ROM content.
"""
import struct, zlib, json, sys
from pathlib import Path

def vli(n):
    b=bytearray()
    while True:
        x=n&127;n>>=7
        if not n:b.append(x|128);return bytes(b)
        b.append(x);n-=1

def svi(n):return vli((abs(n)<<1)|(1 if n<0 else 0))

class Writer:
    def __init__(self,src,dst,tag):
        m=json.dumps({'name':tag,'source_crc32':'%08X'%zlib.crc32(src),'target_crc32':'%08X'%zlib.crc32(dst)},separators=(',',':')).encode()
        self.buf=bytearray(b'BPS1'+vli(len(src))+vli(len(dst))+vli(len(m))+m)
        self.src=src;self.dst=dst;self.src_rel=0;self.tgt_rel=0;self.i=0;self.nsrc=0;self.ntgt=0
        self.idx={src[k:k+16]:k for k in range(0,len(src)-16,2)}
    def add(self,op,size,payload=b''):
        assert size>0
        self.buf+=vli(((size-1)<<2)|op)+payload;self.i+=size
    def source_read(self,n):self.add(0,n)
    def source_copy(self,at,n):
        assert self.src[at:at+n]==self.dst[self.i:self.i+n]
        self.add(2,n,svi(at-self.src_rel));self.src_rel=at+n;self.nsrc+=1
    def target_read(self,data):self.add(1,len(data),data)
    def target_copy(self,at,n):
        self.add(3,n,svi(at-self.tgt_rel));self.tgt_rel=at+n;self.ntgt+=1
    def possible(self,i):
        if i+16>len(self.dst):return None
        k=self.idx.get(self.dst[i:i+16]);return k
    def go(self):
        t=self.dst;s=self.src;end=len(t)
        while self.i<end:
            i=self.i
            if i<len(s) and t[i]==s[i]:
                j=i+1
                while j<len(s) and t[j]==s[j]:j+=1
                self.source_read(j-i);continue
            c=t[i];j=i+1
            while j<end and t[j]==c:j+=1
            if j-i>=32:
                self.target_read(bytes([c]));self.target_copy(i,j-i-1);continue
            k=self.possible(i)
            if k is not None:
                n=16
                while k+n<len(s) and i+n<end and s[k+n]==t[i+n]:n+=1
                if n>=32:self.source_copy(k,n);continue
            j=i+1
            while j<end:
                if j<len(s) and t[j]==s[j]:break
                if j+32<end and t[j:j+32]==t[j:j+1]*32:break
                if j%2==0 and self.possible(j) is not None:break
                j+=1
            self.target_read(t[i:j])
        assert self.i==end
        self.buf+=struct.pack('<II',zlib.crc32(s),zlib.crc32(t))
        self.buf+=struct.pack('<I',zlib.crc32(self.buf))
        return bytes(self.buf)

if __name__=='__main__':
    src,dst,out=map(Path,sys.argv[1:4]);tag=' '.join(sys.argv[4:])
    w=Writer(src.read_bytes(),dst.read_bytes(),tag)
    patch=w.go();out.write_bytes(patch)
    print(json.dumps({'patch':str(out),'bytes':len(patch),'source_copy_blocks':w.nsrc,'rle_blocks':w.ntgt}))
