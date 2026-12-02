"""Deterministic shared audio artwork for preview, thumbnails and MP4 export."""
from pathlib import Path
from PIL import Image, ImageDraw

target=Path(__file__).parent/'static/audio-cover.png'
image=Image.new('RGB',(1280,720),'#eff0fc');draw=ImageDraw.Draw(image)
draw.rounded_rectangle((70,65,1210,655),radius=40,fill='#e4e5fb')
draw.ellipse((475,130,805,460),fill='#5654df')
draw.line([(680,230),(680,350)],fill='white',width=15)
draw.line([(680,230),(738,214),(738,335)],fill='white',width=15)
draw.ellipse((643,332,687,365),fill='white');draw.ellipse((701,317,745,350),fill='white')
for i,height in enumerate([12,22,38,16,55,29,42,64,35,21,48,30,55,19,42,62,33,21,44,29,16]):
    x=384+i*25
    draw.rounded_rectangle((x,548-height/2,x+8,548+height/2),radius=4,fill='#9b99e8')
image.save(target)
print(target)
