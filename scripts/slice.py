import sys
from PIL import Image
im=Image.open(sys.argv[1]); h=im.size[1]; n=0
for y in range(0,h,1300):
    im.crop((0,y,im.size[0],min(h,y+1300))).save(f'{sys.argv[2]}_{n}.png'); n+=1
print(im.size,n)
