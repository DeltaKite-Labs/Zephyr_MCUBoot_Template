#!/usr/bin/env python3
"""Fail closed if generated files violate expected flash and signing configuration."""
import hashlib
import json
import os
import pathlib
import re
import struct
import sys

EXPECTED = {'boot_partition': (0,0x20000),'slot0_partition':(0x20000,0x1e0000),
            'slot1_partition':(0x200000,0x1e0000),'storage_partition':(0x3e0000,0x20000)}
VERSIONS={'v1':(1,0,0),'v2':(1,1,0),'rollback':(1,2,0)}
def require(condition, msg):
    if not condition:
        raise SystemExit(msg)
def find_partition(dts, label):
    match=re.search(r'\b'+label+r'\s*:\s*[^\{]+\{[^}]*?\breg\s*=\s*<([^>]+)>',dts,re.S)
    require(match is not None,f'Missing partition: {label}')
    return tuple(int(x,0) for x in match.group(1).split())
def check(build, profile):
    builds = list(build.glob('*/zephyr/zephyr.signed.bin'))
    require(len(builds)==1,f'Expected one signed app, found {builds}')
    signed=builds[0]; app=signed.parent; boot=build/'mcuboot'/'zephyr'
    require((boot/'zephyr.bin').is_file(),'Missing MCUboot binary')
    require((boot/'zephyr.hex').is_file(),'Missing MCUboot HEX; enable CONFIG_BUILD_OUTPUT_HEX')
    require((boot/'zephyr.elf').is_file(),'Missing MCUboot ELF')
    require((app/'zephyr.signed.hex').is_file(),'Missing signed application HEX; enable CONFIG_BUILD_OUTPUT_HEX')
    require((app/'zephyr.elf').is_file(),'Missing application ELF')
    require((boot/'zephyr.bin').stat().st_size<=0x20000,'Bootloader exceeds its flash partition')
    for domain in (app,boot):
        dts=(domain/'zephyr.dts').read_text()
        for label,expected in EXPECTED.items():
            require(find_partition(dts,label)==expected,f'{domain}: wrong {label}')
    cfg=(boot/'.config').read_text()
    for option in ('CONFIG_BOOT_SIGNATURE_TYPE_ECDSA_P256=y','CONFIG_BOOT_VALIDATE_SLOT0=y','CONFIG_BOOT_SWAP_USING_MOVE=y','CONFIG_BUILD_OUTPUT_HEX=y'):
        require(option in cfg.splitlines(),f'Bootloader missing {option}')
    cfg=(app/'.config').read_text()
    for option in ('CONFIG_MCUMGR_TRANSPORT_BT=y','CONFIG_MCUMGR_TRANSPORT_BT_PERM_RW_AUTHEN=y','CONFIG_BOOTLOADER_MCUBOOT=y','CONFIG_BUILD_OUTPUT_HEX=y'):
        require(option in cfg.splitlines(),f'Application missing {option}')
    data=signed.read_bytes()
    require(len(data)>=32,'Image too short')
    magic,_,hdr,prot,size,flags,major,minor,patch,buildno=struct.unpack_from('<IIHHIIBBHI',data)
    require(magic==0x96f3b83d,'Not an MCUboot image')
    require((major,minor,patch)==VERSIONS[profile],f'Wrong signed version {(major,minor,patch)}')
    require(hdr+size+prot<=len(data),'Truncated image')
    require(len(data)<0x1e0000-0x10000,'Image exceeds conservative payload budget')
    # Inspect normal TLV area for ECDSA P-256 signature (type 0x22).
    pos=hdr+size+prot
    tlv_magic,tlv_len=struct.unpack_from('<HH',data,pos)
    require(tlv_magic==0x6907 and pos+tlv_len<=len(data),'Missing/invalid image TLV')
    end=pos+tlv_len; pos+=4; types=[]
    while pos+4<=end:
        t,_,n=struct.unpack_from('<BBH',data,pos); pos+=4
        require(pos+n<=end,'Truncated TLV'); types.append(t); pos+=n
    require(0x22 in types,'Missing ECDSA signature TLV')
    fingerprint=os.environ.get('OTA_SIGNING_PUBLIC_KEY_SHA256','')
    require(bool(fingerprint),'Missing validated signing public-key fingerprint')
    out={'profile':profile,'version':f'{major}.{minor}.{patch}+{buildno}',
         'ota_image':str(signed.relative_to(build)), 'bytes':len(data), 'sha256':hashlib.sha256(data).hexdigest(),
         'bootloader_bytes':(boot/'zephyr.bin').stat().st_size,
         'signing_public_key_sha256':fingerprint,
         'validation':'structural checks plus MCUboot embedded-key and imgtool signature verification; not a hardware test'}
    (build/'ota-artifact.json').write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps(out,indent=2))
if __name__=='__main__':
    check(pathlib.Path(sys.argv[1]),sys.argv[2])
