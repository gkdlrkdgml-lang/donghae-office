# 동해시 안쪽만 높이를 남긴 지형 타일 만들기(바깥은 해수면 0m) → web/tiles/dem/{z}/{x}/{y}.png
import json, math, os, io, sys, urllib.request
import numpy as np
from PIL import Image
from shapely.geometry import shape
from shapely.ops import unary_union
from shapely import contains_xy
g = json.load(open('web/img/dh_mask.geojson'))
dh = [shape(f['geometry']) for f in g['features'] if f['properties']['k'] == 'dh'][0]
W, S, E, N = 128.86, 37.36, 129.32, 37.68
def t2lng(x, z): return x / 2**z * 360 - 180
def t2lat(y, z): n = math.pi - 2 * math.pi * y / 2**z; return math.degrees(math.atan(math.sinh(n)))
def l2t(lng, lat, z):
    r = math.radians(lat); n = 2**z
    return int((lng + 180) / 360 * n), int((1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * n)
cnt = 0
for z in range(7, 13):
    x0, y0 = l2t(W, N, z); x1, y1 = l2t(E, S, z)
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            u = f'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'
            a = np.array(Image.open(io.BytesIO(urllib.request.urlopen(u, timeout=30).read())).convert('RGB')).astype(np.float64)
            el = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
            px = (np.arange(256) + .5) / 256
            lng = t2lng(x + px, z)
            lat = np.array([t2lat(y + p, z) for p in px])
            LX, LY = np.meshgrid(lng, lat)
            inside = contains_xy(dh, LX, LY)
            el = np.where(inside, np.maximum(el, 1.5), 0.0)  # 바깥(바다·이웃 시군)은 0m
            v = el + 32768
            out = np.zeros((256, 256, 3), np.uint8)
            out[..., 0] = (v // 256).astype(np.uint8); out[..., 1] = (v % 256).astype(np.uint8)
            out[..., 2] = ((v - np.floor(v)) * 256).astype(np.uint8)
            p = f'web/tiles/dem/{z}/{x}'; os.makedirs(p, exist_ok=True)
            Image.fromarray(out).save(f'{p}/{y}.png', optimize=True); cnt += 1
print('tiles', cnt)
