#!/usr/bin/env python3
"""XMLH: native 2 MiB species-gated 68000 ROM animation expansion.
Uses the previously visually validated skeleton base (not a recreation).
Adds robot debris and restrained troll debris. Source ROM required locally;
no copyrighted game graphics copied into patch distribution intentionally.
"""
import argparse, importlib.util, json, os, struct, zlib, hashlib, tempfile
from pathlib import Path
from PIL import Image, ImageDraw

HERE=Path(__file__).resolve().parent
BASE=HERE/'build_xmlh_skeleton_only.py'
spec=importlib.util.spec_from_file_location('skeleton_native_base',BASE)
sk=importlib.util.module_from_spec(spec);spec.loader.exec_module(sk)
U16=sk.u16;U32=sk.u32;W16=sk.w16;W32=sk.w32
META={2:{'name':'robot','list':0x1C2F0,'anim':0x3CBF8},3:{'name':'troll','list':0x1C37C,'anim':0x49844}}
DATA_BEG=0x1BF400;DATA_END=0x1C0000
ART_BEG=0x1CF640;ART_END=0x1D0000
# Colors 12 white,13 gray,14 dark gray,15 black are identical in both team palettes.
NEUTRAL={0,12,13,14,15}

def robot_part(name,variant):
    if name=='gear':
        im=Image.new('P',(16,16));d=ImageDraw.Draw(im)
        for x,y in [(6,0),(9,0),(0,6),(0,9),(14,6),(14,9),(6,14),(9,14)]:d.rectangle((x,y,x+1,y+1),fill=14)
        d.ellipse((2,2,13,13),fill=14,outline=15,width=1);d.ellipse((4,4,11,11),fill=13)
        d.rectangle((6,6,9,9),fill=15);d.point((7,7),fill=12)
        return im.transpose([Image.Transpose.FLIP_LEFT_RIGHT,Image.Transpose.FLIP_TOP_BOTTOM,Image.Transpose.ROTATE_90,Image.Transpose.ROTATE_180][variant])
    if name=='metal_plate':
        im=Image.new('P',(16,8));d=ImageDraw.Draw(im)
        d.polygon([(1,1),(12,0),(15,3),(10,7),(3,6)],fill=14)
        d.line([(2,1),(12,1),(13,3)],fill=12,width=1)
        d.line([(3,6),(10,6),(14,3)],fill=15,width=1)
        d.point((3,3),fill=13);d.point((12,4),fill=15)
        if variant&1:im=im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        return im
    if name=='spring':
        im=Image.new('P',(8,16));d=ImageDraw.Draw(im)
        pts=[(1,1),(6,3),(1,6),(6,9),(1,12),(5,14)]
        if variant&1:pts=[(7-x,y) for x,y in pts]
        d.line(pts,fill=15,width=3);d.line(pts,fill=13,width=1)
        d.rectangle((0,0,7,1),fill=14);d.rectangle((0,14,7,15),fill=14)
        return im
    if name=='sparks':
        im=Image.new('P',(8,8));d=ImageDraw.Draw(im)
        p=[[(3,0),(3,3),(0,5),(4,4),(7,1)],[(4,0),(2,3),(0,5),(3,4),(7,6)],[(0,1),(3,4),(6,0),(4,6),(7,7)],[(1,0),(4,3),(7,1),(3,6),(0,7)]][variant]
        d.line(p,fill=12,width=1);d.point(p[2],fill=13)
        return im
    raise KeyError(name)

def troll_part(name,variant):
    if name=='eye':
        im=Image.new('P',(8,8));d=ImageDraw.Draw(im)
        d.ellipse((1,1,6,6),fill=12,outline=14)
        xx=3+variant%2; yy=3+variant//2
        d.rectangle((xx,yy,xx+1,yy+1),fill=15)
        d.point((2,2),fill=12)
        return im
    if name=='tooth':
        im=Image.new('P',(8,8));d=ImageDraw.Draw(im)
        d.polygon([(2,0),(6,1),(5,4),(3,7),(1,3)],fill=12)
        d.line([(2,0),(2,3),(3,5)],fill=13)
        d.line([(6,1),(5,4),(3,7)],fill=15)
        if variant&1:im=im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        return im
    if name=='uniform':
        im=Image.new('P',(16,8));d=ImageDraw.Draw(im)
        # Team palette indices 2-3 and 5-9 are stock jersey colors on rink screen.
        d.polygon([(1,1),(11,0),(15,3),(9,7),(2,6)],fill=2)
        d.polygon([(2,1),(8,1),(11,3),(4,3)],fill=3)
        d.line([(2,6),(9,7),(14,4)],fill=15,width=1)
        d.line([(1,1),(11,0)],fill=12,width=1)
        if variant&1:im=im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        return im
    if name=='scrap':
        im=Image.new('P',(8,16));d=ImageDraw.Draw(im)
        d.polygon([(0,2),(4,0),(7,3),(5,8),(7,13),(3,15),(1,11)],fill=14)
        d.line([(0,2),(4,0),(7,3)],fill=13,width=1)
        d.line([(1,11),(3,15),(7,13)],fill=15,width=1)
        if variant&1:im=im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        return im
    raise KeyError(name)

ROBOT_SCHEDULE=[[],[],[],[],[],[],[],[],[],[],['gear'],['gear','sparks'],['gear','metal_plate','spring'],['gear','metal_plate','sparks'],['gear','spring']]
TROLL_SCHEDULE=[[],[],['tooth'],['tooth','uniform'],['eye','tooth','uniform'],['eye','uniform','scrap'],['eye','tooth','scrap'],['tooth','scrap'],['eye','uniform'],['uniform','scrap']]

# Hand placed frame-relative offsets which expand outward but stay near each figure.
ROBOT_POS={
 'gear':[(0,0)]*10+[(25,-40),(33,-37),(36,-32),(40,-23),(43,-12)],
 'metal_plate':[(0,0)]*12+[(-40,-30),(-47,-20),(0,0)],
 'spring':[(0,0)]*12+[(-5,-59),(0,0),(-15,-53)],
 'sparks':[(0,0)]*11+[(0,-58),(0,0),(5,-68),(0,0)],
}
TROLL_POS={
 'eye':[(0,0),(0,0),(0,0),(0,0),(-6,-81),(-16,-80),(-24,-70),(0,0),(-32,-53),(0,0)],
 'tooth':[(0,0),(0,0),(9,-72),(20,-79),(28,-77),(0,0),(36,-46),(40,-39),(0,0),(0,0)],
 'uniform':[(0,0),(0,0),(0,0),(-32,-33),(-42,-31),(-49,-21),(0,0),(0,0),(-54,-6),(-57,7)],
 'scrap':[(0,0),(0,0),(0,0),(0,0),(0,0),(34,-19),(39,-10),(41,1),(0,0),(48,16)]
}

def original_anim_frames(b,a):
    count=b[a+3];n=U16(b,a+8);ptr=a+(n>>2);base=U32(b,a+4)
    out=[]
    for i in range(count):
        offset=struct.unpack_from('>h',b,ptr+2*i)[0];fp=base+offset
        out.append([bytes(b[fp+2+j*6:fp+8+j*6]) for j in range(U16(b,fp))])
    return out

def create(source:Path,out:Path,manifest:Path,artpreview:Path):
    original=source.read_bytes();assert len(original)==0x200000 and zlib.crc32(original)==0x3529180F
    with tempfile.TemporaryDirectory() as d:
        stage=Path(d)/'stage.md';m=Path(d)/'stage.json';p=Path(d)/'preview.png'
        sk.build(source,stage,m,p)
        b=bytearray(stage.read_bytes())
    assert set(b[DATA_BEG:DATA_END])=={0},'data reserve not empty'
    assert set(b[ART_BEG:ART_END])=={0},'art reserve not empty'
    art_at=ART_BEG;data_at=DATA_BEG
    changes={};visuals={}
    for species in (2,3):
        info=META[species];name=info['name'];old_list=info['list'];old_anim=info['anim'];n=b[old_anim+3]
        assert U32(b,0x1C48C+species*4)==old_list
        originals=original_anim_frames(original,old_anim)
        assert len(originals)==n
        schedule=ROBOT_SCHEDULE if species==2 else TROLL_SCHEDULE
        positions=ROBOT_POS if species==2 else TROLL_POS
        assert len(schedule)==n
        effects=['gear','metal_plate','spring','sparks'] if species==2 else ['eye','tooth','uniform','scrap']
        assets={}
        for typ in effects:
            variants=[(robot_part if species==2 else troll_part)(typ,i) for i in range(4)]
            offsets=[]
            for im in variants:
                used=set(im.getdata());assert used.issubset(NEUTRAL if species==2 or typ!='uniform' else NEUTRAL|{2,3}), (name,typ,used)
                raw=sk.packtiles(im);assert art_at%32==0 and art_at+len(raw)<=ART_END
                b[art_at:art_at+len(raw)]=raw;offsets.append(art_at);art_at+=len(raw)
            assets[typ]={'offsets':offsets,'size':variants[0].size}
        # Copy the species original animation list and modify only death ID 33.
        new_list=data_at;list_len=35*4
        b[new_list:new_list+list_len]=original[old_list:old_list+list_len];data_at+=list_len
        data_at=(data_at+3)//4*4
        new_anim=data_at;new_base=new_anim+0x90
        # Data begins at explicit point following animation header, variant offset table.
        W16(b,new_anim,U16(original,old_anim));b[new_anim+2]=original[old_anim+2];b[new_anim+3]=n
        W32(b,new_anim+4,new_base)
        table=new_anim+0x30
        for variant in range(8): W16(b,new_anim+8+variant*2,(table-new_anim)*4)
        data_at=new_base;offs=[];neweffects=[]
        for fi,basepieces in enumerate(originals):
            extra=[]
            for typ in schedule[fi]:
                x,y=positions[typ][fi];off=assets[typ]['offsets'][fi%4]
                width,height=assets[typ]['size'];size=((width//8-1)<<2)|(height//8-1)
                assert -128<=x<128 and -128<=y<128
                extra.append(struct.pack('>bbBBH',x,y,size,0,off//32))
            assert len(extra)<=3
            offs.append(data_at-new_base)
            W16(b,data_at,len(basepieces)+len(extra));data_at+=2
            for piece in basepieces+extra:
                b[data_at:data_at+6]=piece;data_at+=6
            neweffects.append(len(extra))
        assert data_at<DATA_END,hex(data_at)
        for fi,delta in enumerate(offs):W16(b,table+2*fi,delta)
        W32(b,new_list+33*4,new_anim);W32(b,0x1C48C+4*species,new_list)
        data_at=(data_at+31)//32*32
        changes[name]={'species':species,'old_list':f'0x{old_list:X}','new_list':f'0x{new_list:X}',
                      'old_anim':f'0x{old_anim:X}','new_anim':f'0x{new_anim:X}',
                      'frame_count':n,'frames_with_debris':[i for i,v in enumerate(neweffects) if v],
                      'new_pieces_per_frame':neweffects,'effects':effects,'new_tiles':{k:[hex(x) for x in v['offsets']] for k,v in assets.items()},
                      'original_pieces_preserved':True}
        visuals[name]={typ:(robot_part if species==2 else troll_part)(typ,0) for typ in effects}
    assert data_at<DATA_END and art_at<ART_END,(hex(data_at),hex(art_at))
    # Compute exact original-game 32-bit checksum and Sega header word.
    assert U32(original,0x1FFD7C)==0x3583AC09
    new_aggregate=sum(U32(b,x) for x in range(0,0x1FFD60,4) if x!=0x18C)&0xffffffff
    W32(b,0x1FFD7C,new_aggregate)
    W16(b,0x18E,0)
    header=sum(U16(b,x) for x in range(0x200,len(b),2))&0xffff
    W16(b,0x18E,header)
    # Baseline and species checks (zero changes outside explicitly patched regions).
    assert U32(b,0x1C48C+4)==0x1BF000
    assert U32(b,0x1C48C)==0x1C264
    assert U32(b,0x1C48C+4*2)==int(changes['robot']['new_list'],16)
    assert U32(b,0x1C48C+4*3)==int(changes['troll']['new_list'],16)
    for species in (4,5,6):assert U32(original,0x1C48C+4*species)==U32(b,0x1C48C+4*species)
    assert sum(U32(b,x) for x in range(0,0x1FFD60,4) if x!=0x18C)&0xffffffff==U32(b,0x1FFD7C)
    assert sum(U16(b,x) for x in range(0x200,len(b),2))&0xffff==U16(b,0x18E)
    out.write_bytes(b)
    # Visual catalogue of newly inserted art, scaled nearest neighbor only.
    sheet=Image.new('RGB',(1000,320),(23,25,30));draw=ImageDraw.Draw(sheet)
    for row,(name,items) in enumerate(visuals.items()):
        draw.text((10,row*160+10),name.upper(),fill='white')
        for col,(typ,im) in enumerate(items.items()):
            pal={0:(23,25,30),12:(255,255,255),13:(145,145,145),14:(72,72,72),15:(0,0,0),2:(95,141,89),3:(144,190,111)}
            p=Image.new('RGB',im.size);p.putdata([pal[v] for v in im.getdata()]);p=p.resize((im.width*5,im.height*5),Image.Resampling.NEAREST)
            sheet.paste(p,(30+col*240,row*160+40));draw.text((30+col*240,row*160+128),typ,fill='white')
    sheet.save(artpreview)
    data={'title':'XMLH species-specific animation candidate','source_crc32':f'{zlib.crc32(original):08X}',
          'target_crc32':f'{zlib.crc32(b):08X}','source_sha256':hashlib.sha256(original).hexdigest(),
          'target_sha256':hashlib.sha256(b).hexdigest(),'source_bytes':len(original),'target_bytes':len(b),
          'skeleton':'preserved visually tested v0.5.2 skeleton-only bones, without added blood or eyes',
          'species':changes,'data_end':hex(data_at),'art_end':hex(art_at),
          'current_status':'ROM compile and structural validation only; new robot/troll effects need independent in-game screenshot QA',
          'limitations':['Original existing death imagery remains','No new hazard systems or stadiums implemented','No playable Football graphics modifications in this build']}
    manifest.write_text(json.dumps(data,indent=2)+'\n')
    print(json.dumps({'target_crc32':data['target_crc32'],'data_end':data['data_end'],'art_end':data['art_end'],'species':list(changes)},indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('target',type=Path);p.add_argument('manifest',type=Path);p.add_argument('preview',type=Path)
    a=p.parse_args();create(a.source,a.target,a.manifest,a.preview)
