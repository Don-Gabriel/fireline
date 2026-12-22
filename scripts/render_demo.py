"""Make a 126-second UHD demonstration from scripts/demo_capture.py and measured results.

Requires Pillow, numpy, and FFmpeg on PATH. No paid APIs, remote media or personal records.
"""
from __future__ import annotations

import argparse
from functools import lru_cache
import json
import os
from pathlib import Path
import subprocess
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "outputs/demo"
END = 126
W,H = 3840,2160
PAPER,INK,ORANGE,TEAL,MUTED = "#f4f1e7","#102235","#fc8456","#75d5bf","#bdcbd0"
FONTS = Path(os.getenv("WINDIR","C:/Windows"))/"Fonts"
EVIDENCE = json.loads((ROOT/"data/results/evidence.json").read_text(encoding="utf-8"))
POOL = EVIDENCE["baselines"]["pooled"]["strategies"]
OUR = POOL["min-cut containment"]
OTHER = POOL["greedy line"]
SCENES = [
    (0,"opening", "Fireline", "Can crews reach a line before the fire does?"),
    (6,"risk","Start with the morning bulletin","Rank the district by risk. This offline exercise replays recorded weather."),
    (12,"tomorrow","Watch the pattern change","The map ranks individual squares. The list highlights ten separate blocks."),
    (18,"start","A caller reports smoke","The duty officer opens a 6.4 km sheet. Each cell represents 100 metres."),
    (24,"pin","Locate the report","The officer marks a point near Masinagudi and checks the available crews."),
    (30,"forecast","Follow the possible spread","Vary the wind and watch the area at risk change over the next eight hours."),
    (40,"units","Choose the team","The roster shows who is free. This exercise uses four crews and one helicopter."),
    (47,"incident","Issue the first order","The planner looks for a continuous line the assigned units can reach in time."),
    (53,"phone","Review the proposed task","The phone flags simulated timing conflicts in English and Tamil before showing the task."),
    (62,"input","The wind changes","At minute 80, a field report changes the forecast and triggers a fresh plan."),
    (68,"updated","Read the revised order","The desk records which tasks changed. Red warnings flag a threatened return route."),
    (75,"report","Close the exercise","Compare the first forecast with the revised simulation. These are modelled outcomes."),
    (82,"compare","Replay one fire three ways","In a separate experiment, the starting point, weather and units are identical."),
    (101,"results","What changed across 400 fires?","On four reference sites, minimum cut held a similar area with fewer actions."),
    (113,"district","Does it travel to new locations?","At 20 more locations, the strongest strategy depends on the measure."),
    (121,"end","Fireline","Research prototype for simulated exercises. Field validation remains essential."),
]


@lru_cache(None)
def font(size,style="normal"):
    windows = dict(normal="segoeui.ttf",bold="segoeuib.ttf",serif="georgia.ttf",mono="consola.ttf")
    linux = dict(normal="DejaVuSans",bold="DejaVuSans-Bold",serif="DejaVuSerif",mono="DejaVuSansMono")
    path=FONTS/windows[style]
    return ImageFont.truetype(str(path) if path.exists() else linux[style]+".ttf",size)


def text(draw,xy,s,size,color=PAPER,style="normal",width=None):
    f=font(size,style)
    while width and f.getlength(s)>width:
        size-=2
        f=font(size,style)
    draw.text(xy,s,font=f,fill=color,anchor="lt")


def asset(name):
    return Image.open(SRC/(name+".jpg")).convert("RGB")


def put(canvas,image,box):
    x,y,w,h=box
    image.thumbnail((w,h),Image.Resampling.LANCZOS)
    canvas.paste(image,(x+(w-image.width)//2,y+(h-image.height)//2))


def line(draw,x,y,w,color,h=9):
    if w>0:
        draw.rectangle((x,y,x+w,y+h-1),fill=color)


def frame(scene,t):
    start,key,title,caption=SCENES[scene]
    local=t-start
    img=Image.new("RGB",(W,H),INK)
    d=ImageDraw.Draw(img)
    text(d,(135,89),"F I R E L I N E     /     N I L G I R I S",46,TEAL,"bold")
    text(d,(3060,89),f"EXERCISE     {scene+1:02} / {len(SCENES)}",48,MUTED,"mono")
    line(d,135,184,3570,"#506072",3)
    if key in ("opening","end"):
        tick=min(96,int(local*8)+ (0 if key=="opening" else 48))
        a=asset(f"frame{tick:03}").crop((753,258,1710,1218))
        b=asset(f"frame{tick:03}").crop((2787,258,3748,1218))
        for x,pic,label in [(1670,a,"No response"),(2700,b,"Minimum cut")]:
            img.paste(pic,(x,586))
            text(d,(x,1610),label,55,MUTED)
        text(d,(125,560),"Fireline",300,PAPER,"serif")
        line(d,142,972,int(1130*min(1,local/1.3)),ORANGE,18)
        text(d,(140,1110),"A wildfire planning",104)
        text(d,(140,1240),"exercise for the Nilgiris",104,width=1440)
        text(d,(145,1550),"VOLENTE DYNAMICS   /   OTY167",53,TEAL,"bold")
    elif key in ("results","district"):
        text(d,(135,310),title,143,PAPER,"serif")
        if key=="results":
            rows=[("Burned area","ha","ha",1),("Firefighting actions","actions","",1),("Containment","containment_min","min",0),("Travel","travel_km","km",1)]
            metrics=[(label,unit,OTHER[k],OUR[k],digits) for label,k,unit,digits in rows]
        else:
            district=json.loads((ROOT/"data/results/district.json").read_text(encoding="utf-8"))
            def value(speed,field):
                return [next(r[field] for r in district["table"] if r["speed"]==speed and r["condition"]=="all" and r["strategy"]==s) for s in ("greedy line","min-cut containment")]
            metrics=[("Normal spread  /  area","ha",*value(1,"ha"),2),
                     ("Double spread  /  area","ha",*value(2,"ha"),2),
                     ("Double spread  /  contained","%",*(100*x for x in value(2,"contained")),0)]
        for x,color,name in ((1370,ORANGE,"Greedy line"),(2250,TEAL,"Minimum cut")):
            line(d,x,604,84,color,26)
            text(d,(x+110,586),name,59,PAPER,"bold")
        for j,(label,unit,gl,mc,digits) in enumerate(metrics):
            y=770+j*275
            text(d,(143,y+40),label,75,PAPER,"normal",1140)
            prog=min(1,max(0,(local-0.54*j)/1.15))
            for i,n in enumerate((gl,mc)):
                color=(ORANGE,TEAL)[i]
                length=1750*n/max(gl,mc)
                line(d,1370,y+90*i,int(length*(1-(1-prog)**3)),color,59)
                text(d,(3210,y+90*i),f"{n:.{digits}f} {unit}",64,color,"bold")
    elif key in ("units","input","phone","report"):
        text(d,(138,354),title,123,PAPER,"serif",1980)
        story={
          "units":["Select the available units.","Check the travel distances.","Open one incident record."],
          "input":["Record the elapsed time.","Enter the new wind.","Recompute the assignment."],
          "phone":["Same unit. Same numbers.","Check the warning first.","The order stays readable offline."],
          "report":["First forecast","Revised forecast","No-response comparison"]}[key]
        for i,s in enumerate(story):
            y=790+284*i
            line(d,145,y-55,1730,"#465c69",3)
            text(d,(145,y+10),f"0{i+1}",58,ORANGE if local>i*1.35 else MUTED,"mono")
            text(d,(307,y),s,81,PAPER if local>=i*1.35 else MUTED,"normal",1620)
            if local>i*1.35:
                line(d,145,y-55,int(min(1,(local-i*1.35)/.65)*680),ORANGE,7)
        if key=="phone":
            for j,lang in enumerate(["en","ta"]):
                x=1950+j*884
                put(img,asset("order-"+lang),(x,260,850,1600))
                line(d,x+61,1885,728,TEAL if (local<4)==(j==0) else "#465c69",9)
        elif key=="report":
            put(img,asset(key).crop((959,0,2880,1786)),(1940,215,1860,1710))
        else:
            # Native-resolution crop of the control column, with its matching incident map.
            put(img,asset("forecast8" if key=="units" else "incident").crop((735,240,1975,1470)),(1960,470,820,950))
            put(img,asset(key).crop((2705,48 if key=="units" else 360,3810,1740)),(2765,240,1040,1640))
    else:
        if key=="compare":
            # One frame per simulator step, with a short hold on the final state.
            shot=f"frame{min(96,int(local*6)):03}"
            img.paste(asset(shot).crop((710,44,3790,1498)),(380,396))
        else:
            shot="forecast"+str([1,2,4,8][min(3,int(local/2.5))]) if key=="forecast" else key
            panel=asset(shot)
            if key in ("risk","tomorrow"):
                panel=panel.crop((0,47,3840,1800))
            put(img,panel,(110,365,3620,1520))
        text(d,(136,225),title,92,PAPER,"serif")
    line(d,135,1944,3570,"#405563",5)
    line(d,135,1944,int(3570*t/END),ORANGE,8)
    text(d,(136,2017),caption,65,PAPER,"normal",3550)
    return img


def soundtrack():
    """An original, low-volume pulse with a four-chord cycle and softer chapter cues."""
    rate=48000
    data=np.zeros(END*rate,dtype=np.float32)
    def voice(start,seconds,pitch,gain,decay):
        start=int(start*rate)
        n=min(len(data)-start,round(rate*seconds))
        if n<=0: return
        t=np.arange(n)/rate
        phase=2*np.pi*440*2**((pitch-69)/12)*t
        env=np.exp(-t*decay)*np.minimum(t*28,1)*np.minimum((n/rate-t)*5,1)
        data[start:start+n]+=(gain*env*(np.sin(phase)+.14*np.sin(phase*2.002)))
    chords=[[38,45,53,57,64],[34,41,50,53,60],[41,48,52,57,60],[36,43,50,55,64]]
    for i in range(42):
        chord=chords[i%4]
        for k,note in enumerate(chord):
            voice(3*i+.042*k,4.3,note,.052 if k else .071,.65)
        for k in range(4):
            voice(i*3+.75*k,.59,chord[0]+12,.044,6.5)
            if i%4 or k!=1:voice(3*i+.75*k+.375,1.4,chord[(2,4,3,4)[k]]+12,.033,3.3)
    for start,*_ in SCENES:
        voice(start,1.2,74,.043,4.5)
    data[:rate]*=np.linspace(0,1,rate)
    data[-rate*3:]*=np.linspace(1,0,3*rate)
    with wave.open(str(SRC/"pulse.wav"),"wb") as f:
        f.setparams((1,2,rate,0,"NONE","not compressed"))
        f.writeframes((data*30000).astype("<i2").tobytes())


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--proof",action="store_true")
    parser.add_argument("--software",action="store_true")
    opt=parser.parse_args()
    assert json.loads((SRC/"verified.json").read_text())["steps"]==96
    if opt.proof:
        for i,(t,key,_,_) in enumerate(SCENES):
            im=frame(i,t+3.5)
            im.thumbnail((970,545))
            im.save(SRC/("proof-"+key+".jpg"),quality=94)
        return
    soundtrack()
    manifest=SRC/"frames.ffconcat"
    output=ROOT/"outputs/Fireline-4K.mp4"
    # Encode unique states. The final CFR conversion holds each state for its exact duration.
    with manifest.open("w",encoding="utf-8") as f:
        f.write("ffconcat version 1.0\n")
        for i,(start,key,_,_) in enumerate(SCENES):
            end=SCENES[i+1][0] if i+1<len(SCENES) else END
            print(start,key,flush=True)
            if key=="compare": points=[k/6 for k in range(97)]
            elif key in ("opening","end"): points=[k/8 for k in range((end-start)*8)]
            elif key=="forecast": points=[0,2.5,5,7.5]
            elif key in ("results","district","units","input","report","phone"): points=[k/12 for k in range(52)]
            else: points=[0]
            for j,t in enumerate(points):
                name=f"edit-{i:02}-{j:03}.jpg"
                frame(i,start+t).save(SRC/name,quality=95,subsampling=0)
                stop=points[j+1] if j+1<len(points) else end-start
                f.write(f"file '{name}'\noption framerate 24\nduration {stop-t:.8f}\n")
        f.write(f"file '{name}'\noption framerate 24\n")
    codec=["-c:v","libx264","-preset","veryfast","-threads","5","-crf","19"] if opt.software else [
        "-c:v","h264_nvenc","-preset","p4","-rc","vbr","-cq","19","-b:v","4M","-maxrate","18M","-bufsize","32M"]
    subprocess.run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",str(manifest),"-i",str(SRC/"pulse.wav"),
                    "-filter_threads","3","-vf","fps=24,scale=out_color_matrix=bt709:in_range=full:out_range=tv,format=yuv420p",
                    *codec,"-colorspace","bt709","-color_trc","bt709","-color_primaries","bt709",
                    "-af","volume=10.5dB","-c:a","aac","-b:a","128k","-t",str(END),"-movflags","+faststart",str(output)],check=True)
    print(output,output.stat().st_size)


if __name__=="__main__":
    main()
