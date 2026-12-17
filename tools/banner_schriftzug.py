"""Draws the banner lettering „OVERCLOCKED“ in the style of the Sonic Riders logo (user 2026-12-09,
variant C: italic and bold, white to light blue like „RIDERS“, dark blue outline, blue shadow, red first
letter like the red R). Own drawing, no game data.

    python tools/banner_schriftzug.py   -> tools/bilder/banner_overclocked_schrift.png (96 x 10)
"""
import os
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
F = {
 "E": ["#####","#....","#....","####.","#....","#....","#####"],
 "X": ["#...#","#...#",".#.#.","..#..",".#.#.","#...#","#...#"],
 "T": ["#####","..#..","..#..","..#..","..#..","..#..","..#.."],
 "N": ["#...#","##..#","#.#.#","#..##","#...#","#...#","#...#"],
 "D": ["####.","#...#","#...#","#...#","#...#","#...#","####."],
 "O": [".###.","#...#","#...#","#...#","#...#","#...#",".###."],
 "V": ["#...#","#...#","#...#","#...#",".#.#.",".#.#.","..#.."],
 "R": ["####.","#...#","#...#","####.","#.#..","#..#.","#...#"],
 "C": [".###.","#...#","#....","#....","#....","#...#",".###."],
 "L": ["#....","#....","#....","#....","#....","#....","#####"],
 "K": ["#...#","#..#.","#.#..","##...","#.#..","#..#.","#...#"],
}

def riders(text, oben, unten, rot_erstes=False):
    W,H=96,10; y0=1; sp=7
    tw=len(text)*sp-1+2; x0=(W-tw)//2
    on={}
    for i,ch in enumerate(text):
        for y,row in enumerate(F[ch]):
            sh=(6-y)//3                      # italic: upper rows to the right (2 px)
            for x,c in enumerate(row):
                if c=="#":
                    for b in (0,1):          # bold: double width
                        on[(x0+i*sp+x+b+sh, y0+y)]=i
    img=Image.new("RGBA",(W,H),(0,0,0,0)); px=img.load()
    navy=(12,22,90,255); schatten=(40,80,190,255)
    for (x,y) in on:                         # shadow down-right
        for p in ((x+1,y+1),(x+1,y+2),(x,y+2)):
            if 0<=p[0]<W and 0<=p[1]<H: px[p]=schatten
    for (x,y) in on:                         # outline
        for dx in (-1,0,1):
            for dy in (-1,0,1):
                p=(x+dx,y+dy)
                if p not in on and 0<=p[0]<W and 0<=p[1]<H: px[p]=navy
    for (x,y),i in on.items():
        t=(y-y0)/6
        if rot_erstes and i==0: c=(235,int(70-30*t),int(40-20*t))
        else: c=tuple(int(a+(b-a)*t) for a,b in zip(oben,unten))
        px[x,y]=c+(255,)
    return img

if __name__ == "__main__":
    riders("OVERCLOCKED", (255, 255, 255), (120, 170, 240), rot_erstes=True).save(
        os.path.join(ROOT, "tools", "bilder", "banner_overclocked_schrift.png"))
