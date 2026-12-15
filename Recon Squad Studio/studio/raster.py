"""Software renderer for the 256 px Studio portrait.

All draw calls share a depth buffer. Larger values are nearer the camera.
Horizontal scanlines limit the work for narrow or partly visible strands.
"""
import numpy as np


_LIMIT = 196608
# Keep the recruit icon's perspective and turn enough toward the viewer
# for a far eye to remain visible behind long bangs. Both sides share this yaw.
_YAW = np.deg2rad(40.)
CA, SA = np.cos(_YAW), np.sin(_YAW)
_DISTANCE = 64.
_FOCUS = 6.
VIEW = np.array([-SA,0,CA],np.float32)


def _batches(lengths):
    """Split ragged runs into bounded arrays of row number and local index."""
    ends = lengths.cumsum(dtype=np.int64)
    if not len(ends):
        return
    i = 0
    before = 0
    while i < len(ends):
        j = max(i + 1, int(ends.searchsorted(before + _LIMIT, side="right")))
        count = int(ends[j - 1]) - before
        if count:
            owner = np.repeat(np.arange(i, j, dtype=np.int32), lengths[i:j])
            local = np.arange(count, dtype=np.int32)
            starts = (ends[i:j] - before).astype(np.int32) - lengths[i:j]
            local -= starts[owner - i]
            yield owner, local
        i = j
        before = int(ends[j - 1])


def _interval(a, b, size):
    # Pixel centers lie half a unit from the image boundary.
    lo = np.ceil(np.minimum(a, b) - .500001).clip(0, size).astype(np.int32)
    hi = np.floor(np.maximum(a, b) + .500001).clip(0, size).astype(np.int32)
    return lo, np.maximum(hi - lo, 0)


def _sample(tex, u, v):
    """Wrapped bilinear samples. The top left texel center is (.5/w, .5/h)."""
    h, w = tex.shape
    x = (u - np.floor(u)) * w - .5
    y = (v - np.floor(v)) * h - .5
    i = np.floor(x)
    j = np.floor(y)
    x -= i
    y -= j
    i = i.astype(np.int32) % w
    j = j.astype(np.int32) % h
    ii, jj = (i + 1) % w, (j + 1) % h
    return ((tex[j, i] * (1 - x) + tex[j, ii] * x) * (1 - y)
            + (tex[jj, i] * (1 - x) + tex[jj, ii] * x) * y)


def _resize_axis(data):
    """Resample premultiplied RGBA along the first axis to 256 samples."""
    n = len(data)
    if n == 256:
        return data
    if n % 256 == 0:
        return data.reshape((256, n // 256) + data.shape[1:]).mean(axis=1)
    if n < 256:
        p = ((np.arange(256, dtype=np.float32) + .5) * (n / 256) - .5).clip(0, n - 1)
        i = p.astype(np.int32)
        f = (p - i).astype(np.float32)[:, None, None]
        return (1 - f) * data[i] + f * data[np.minimum(i + 1, n - 1)]
    # Fractional box filter for sizes such as 384.
    integral = np.empty((n + 1,) + data.shape[1:], np.float32)
    integral[0] = 0
    data.cumsum(axis=0, out=integral[1:])
    p = np.arange(257, dtype=np.float32) * (n / 256)
    i = p.astype(np.int32)
    f = (p - i).astype(np.float32)[:, None, None]
    limits = integral[i] + f * data[np.minimum(i, n - 1)]
    return np.diff(limits, axis=0) * (256 / n)


class Canvas:
    def __init__(self, size=512, center=(0, 156), span=34, outline=False, *, other_side=False, perspective=False):
        # Sample the opposite side in model space. Screen handedness stays
        # fixed so the icon still faces the same way on the HUD.
        self.perspective = perspective
        self.side = -1 if other_side else 1
        self.view = VIEW * np.array([self.side,1,1],np.float32)
        self.size = int(size)
        self.center = tuple(float(v) for v in center)
        self.span = float(span)
        self.outline = outline
        if not (1 <= self.size <= 4096 and len(self.center) == 2 and
                np.isfinite((*self.center, self.span)).all() and self.span > 0):
            raise ValueError("Invalid portrait camera")
        self.depth = np.full((self.size, self.size), -np.inf, np.float32)
        self.color = np.zeros((self.size, self.size, 3), np.uint8)

    @classmethod
    def scout(cls, size, strands, *, other_side=False):
        """Keep the standard crop unless tall hair needs more headroom."""
        center = (-.9, 153.55)
        span = 256. / 7.
        for xyz, *_ in strands:
            # Fit the nearer of the two projections for each high strand.
            # Computing both together keeps the scale identical across views.
            x, y, z = xyz.T
            near = CA*z + SA*np.abs(x)
            if np.any(near >= _DISTANCE):
                raise ValueError("Hair geometry crosses the portrait camera")
            height = (y-center[1])*(_DISTANCE-_FOCUS)/(_DISTANCE-near)
            span = max(span, float(height.max()) / .48)
        return cls(size, center=center, span=span, other_side=other_side,
                   perspective=True)

    def project(self, xyz):
        p = np.asarray(xyz, dtype=np.float64).reshape(-1, 3)
        x, y, z = p.T
        scale = self.size / self.span
        with np.errstate(invalid="ignore", over="ignore"):
            depth = CA*z - SA*self.side*x
            if self.perspective:
                if np.any(depth >= _DISTANCE):
                    raise ValueError("Geometry crosses the portrait camera")
                scale = scale * (_DISTANCE-_FOCUS) / (_DISTANCE-depth)
            return np.stack(((CA*self.side*x + SA*z - self.center[0]) * scale + self.size/2,
                             (self.center[1] - y) * scale + self.size/2,
                             depth), axis=1)

    def draw(self, xyz, faces, colors, uv=None, opacity=None, bias=0., threshold=.5,
             brightness=None, shader=None, wrap_opacity=True):
        self.draw2d(self.project(xyz), faces, colors, uv, opacity, bias, threshold, brightness, shader, wrap_opacity)

    def draw2d(self, projected_xyz, faces, colors, uv=None, opacity=None, bias=0., threshold=.5,
               brightness=None, shader=None, wrap_opacity=True):
        """Draw triangles with optional H x W alpha and brightness (1 = unchanged)."""
        p = np.asarray(projected_xyz, np.float64).reshape(-1, 3)
        f = np.asarray(faces)
        if not p.size or not f.size:
            return
        if f.dtype.kind not in "iu" or not np.isfinite(bias):
            raise ValueError("Invalid portrait indices or bias")
        f = f.reshape(-1, 3)
        f = f[((f >= 0) & (f < len(p))).all(axis=1)].astype(np.int32, copy=False)
        col = np.broadcast_to(np.asarray(colors, np.float32), (len(p), 3))
        good = (np.abs(p) < 1e10).all(axis=1) & np.isfinite(col).all(axis=1)
        if opacity is not None or brightness is not None or shader is not None:
            uv = np.asarray(uv, np.float32)
            if uv.shape != (len(p), 2):
                raise ValueError("Texture needs one UV per vertex")
            if opacity is not None:
                opacity = np.asarray(opacity, np.float32)
                if opacity.ndim != 2 or not opacity.size:
                    raise ValueError("Invalid opacity texture")
            if brightness is not None:
                brightness = np.asarray(brightness, np.float32)
                if brightness.ndim != 2 or not brightness.size:
                    raise ValueError("Invalid brightness texture")
            good &= (np.abs(uv) < 1e8).all(axis=1)
        f = f[good[f].all(axis=1)]
        if not len(f):
            return
        # Sort the triangle endpoints vertically. Its long edge is A -> C.
        order = np.argsort(p[f, 1], axis=1)
        f = np.take_along_axis(f, order, axis=1)
        a, b, c = p[f].transpose(1, 2, 0)
        if self.perspective:
            inv_a, inv_b, inv_c = (1. / (_DISTANCE - vert[2]) for vert in (a, b, c))
        x, y = a[:2]
        bx, by = b[0] - x, b[1] - y
        cx, cy = c[0] - x, c[1] - y
        det = bx * cy - by * cx
        first, height = _interval(y, c[1], self.size)
        height[np.abs(det) < 1e-8] = 0
        depth = self.depth.ravel()
        color = self.color.reshape(-1, 3)
        for tri, local in _batches(height):
            sy = first[tri] + local
            sample = sy + .5
            diff = sample - b[1, tri]
            side = np.where(diff < 0, 0, 2)
            third = p[f[tri, side]]
            denom = third[:, 1] - b[1, tri]
            t = np.divide(diff, denom, out=np.zeros_like(diff), where=denom != 0)
            short = b[0, tri] + (third[:, 0] - b[0, tri]) * t.clip(0, 1)
            long = x[tri] + cx[tri] * ((sample - y[tri]) / cy[tri]).clip(0, 1)
            start, width = _interval(short, long, self.size)
            for row, offset in _batches(width):
                idx = tri[row]
                sx = start[row] + offset
                pixel = sy[row] * self.size + sx
                dx = sx + .5 - x[idx]
                dy = sy[row] + .5 - y[idx]
                wb = (dx * cy[idx] - dy * cx[idx]) / det[idx]
                wc = (dy * bx[idx] - dx * by[idx]) / det[idx]
                if self.perspective:
                    # Correct the barycentric weights before interpolating
                    # depth, colors and texture coordinates across a triangle.
                    wa = (1 - wb - wc) * inv_a[idx]
                    wb *= inv_b[idx]
                    wc *= inv_c[idx]
                    total = wa + wb + wc
                    wb /= total
                    wc /= total
                z = (a[2, idx] + (b[2, idx]-a[2, idx])*wb
                     + (c[2, idx]-a[2, idx])*wc + bias).astype(np.float32)
                keep = (z > depth[pixel]) & np.isfinite(z)
                if not keep.any():
                    continue
                z, pixel = z[keep], pixel[keep]
                ia, ib, ic = f[idx[keep]].T
                wb, wc = wb[keep].astype(np.float32), wc[keep].astype(np.float32)
                wa = 1 - wb - wc
                if opacity is not None or brightness is not None or shader is not None:
                    u = uv[ia, 0]*wa + uv[ib, 0]*wb + uv[ic, 0]*wc
                    v = uv[ia, 1]*wa + uv[ib, 1]*wb + uv[ic, 1]*wc
                if opacity is not None:
                    alpha = _sample(opacity, u, v)
                    if threshold is None:
                        # Alpha-to-coverage for overlapping strands in a 3x3 sample grid.
                        sample_y,sample_x = divmod(pixel,self.size)
                        sample = ((sample_y%3)*3+sample_x%3)*5%9
                        solid = alpha >= (sample+.5)/9.
                    else:
                        solid = alpha >= threshold
                    if not wrap_opacity:
                        # Eye decals shrink within a single UV tile.
                        solid &= (u >= 0) & (u < 1) & (v >= 0) & (v < 1)
                    pixel, z = pixel[solid], z[solid]
                # Surface visibility must be settled across this entire batch,
                # including multiple intersections at the same pixel.
                np.maximum.at(depth, pixel, z)
                win = depth[pixel] == z
                dst = pixel[win]
                if opacity is not None:
                    win = np.flatnonzero(solid)[win]
                rgb = (col[ia[win]] * wa[win,None] + col[ib[win]] * wb[win,None]
                       + col[ic[win]] * wc[win,None])
                if brightness is not None:
                    factor = _sample(brightness, u[win], v[win])
                    rgb *= np.nan_to_num(factor, nan=1.0, posinf=1.0, neginf=1.0)[:,None]
                if shader is not None:
                    rgb = shader(rgb, u[win], v[win], ia[win], ib[win], ic[win],
                                 wa[win,None], wb[win,None], wc[win,None])
                color[dst] = np.rint(rgb).clip(0, 255).astype(np.uint8)

    def finish(self,before_hair):
        """Use visible depth for subtle ink edges and soft contact shadows."""
        from PIL import Image,ImageFilter
        depth=self.depth
        mask=np.isfinite(depth)
        z=np.where(mask, depth, -128.)
        unit=self.size/256
        # The inner edge, rather than a surrounding matte, keeps the thin
        # hair cards and the edge of the alpha channel antialiased.
        ink=np.zeros_like(depth)
        shadow=np.zeros_like(depth)
        for width,weight in ((.53,.61),(1.,.28),(2.,.11)):
            radius=max(1,round(width*unit))
            pad=np.pad(z,radius,mode='edge')
            for x,y in ((1,0),(-1,0),(0,1),(0,-1)):
                i,j=(1+x)*radius,(1+y)*radius
                delta=z-pad[j:j+self.size,i:i+self.size]
                ink=np.maximum(ink,weight*np.clip((delta-.65*width-.22)/.96,0,1))
                if y<=0:
                    shadow+=weight*np.clip((-delta-.43*width-.18)/.77,0,1)*.33
        soft=Image.fromarray(np.uint8(255*shadow.clip(0,1)))
        blur=np.asarray(soft.filter(ImageFilter.GaussianBlur(1.35*unit)),np.float32)/255
        # Strand coverage already has contact shadows. Do not outline
        # individual hair cards where their surfaces cross.
        hair=mask & (depth>before_hair)
        ink[hair]*=.18
        blur[hair]*=.55
        shadow[hair]*=.26
        rgb=self.color[mask].astype('f')
        # Preserve black hair detail and bring out the material midtones on
        # dark HUD backgrounds. No baked backdrop, glow or alpha expansion.
        rgb=(rgb-55.)*1.052+54.
        rgb*=1-.56*blur[mask,None]-.25*shadow[mask,None]
        rgb+=(np.minimum(rgb,[32.,19.,23.])-rgb)*ink[mask,None]
        self.color[mask]=np.rint(rgb).clip(0,255).astype('u1')

    def rgba(self, outline=None):
        visible = np.isfinite(self.depth)
        data = np.zeros((self.size, self.size, 4), np.float32)
        data[:, :, :3] = self.color
        data[:, :, 3] = visible
        if outline is None:
            outline = self.outline
        if outline:
            border = visible
            for _ in range(max(1, round(self.size/320))):
                pad = np.pad(border, 1)
                border = (pad[1:-1, 1:-1] | pad[:-2, 1:-1] | pad[2:, 1:-1]
                          | pad[1:-1, :-2] | pad[1:-1, 2:])
            data[border & ~visible] = (20, 15, 23, 1)
        if hasattr(self, 'composite_lens'):
            self.composite_lens(self.depth, data)
        small = _resize_axis(_resize_axis(data).swapaxes(0, 1)).swapaxes(0, 1)
        alpha = small[:, :, 3:4]
        rgb = small[:, :, :3]
        np.divide(rgb, alpha, out=rgb, where=alpha > .001)
        alpha *= 255
        return np.ascontiguousarray(np.rint(small).clip(0, 255), dtype=np.uint8)
