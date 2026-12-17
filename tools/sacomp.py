import struct,sys
def sacompgc_decompress(f):
    st=f.rfind(b'SaCo')
    if st<0: return f
    src=f[st:]
    size=struct.unpack_from('>I',src,8)[0]&0x0FFFFFFF
    obits=src[12]; sbits=src[13]
    out=bytearray(size)
    rp=16; buf=0; rem=0
    def get(n):
        nonlocal rp,buf,rem
        if rem<n:
            need=n-rem
            ret=(buf<<need)&0xFFFFFFFF
            w=struct.unpack_from('>I',src,rp)[0]; rp+=4
            ret|=w & ((1<<need)-1)
            rem=32-need; buf=w>>need
            return ret
        ret=buf&((1<<n)-1); buf>>=n; rem-=n
        return ret
    w=0
    while w<size:
        if get(1):
            out[w]=get(8); w+=1
        else:
            back=get(obits)+1; n=get(sbits)+2
            s=w-back
            for i in range(n): out[w]=out[s+i]; w+=1
    return bytes(out)
if __name__=='__main__':
    d=sacompgc_decompress(open(sys.argv[1],'rb').read())
    open(sys.argv[2],'wb').write(d); print(len(d), d[:0x40].hex())
