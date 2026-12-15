"""Fit-preserving face refinement for the local Studio portrait camera."""
import numpy as np


def upper_weight(rest):
    """Preserve forehead and cheek landmarks outside the eyelid joins."""
    x,y,z = rest.T
    brow = np.clip((y-156.45)/1.10,0,1)
    temple = np.clip((abs(x)-5.65)/.95,0,1)
    upper = np.maximum(brow,temple)*np.clip((y-151.)/2.,0,1)
    return upper*np.clip((z-1.6)/2.,0,1)*np.clip((166.-y)/2.,0,1)


def _edges(tri, nv):
    a, b, c = tri.T
    src, dst = np.r_[a,b,c], np.r_[b,c,a]
    key = np.minimum(src, dst) * nv + np.maximum(src, dst)
    order = np.argsort(key, kind="stable")
    key = key[order]
    first = np.r_[0, np.flatnonzero(key[1:] != key[:-1]) + 1]
    count = np.diff(np.r_[first, len(order)])
    return src, dst, order, first, count


def _nape(v, tri, loop):
    """Continue the rear neck between scalp and collar on the neutral rig."""
    at = int(v[loop,0].argmax())
    ids = np.roll(loop, -at)
    if not (v[ids[0],0] > 5 and v[ids[14],0] < -5 and
            v[ids[:15],1].min() > 152 and v[ids[7],2] < -8):
        return v, tri
    old = ids[:15]
    top = v[old].copy()
    radial = top[1:-1,0] / top[0,0]
    curve = (top[1:-1,2]-top[0,2]) / top[0,0]
    for j in range(1,7):
        left, right = ids[-j], ids[14+j]
        x,y,z = v[left]
        ring = np.column_stack((radial*x, np.full_like(curve,y), z+x*curve))
        new = np.r_[left, len(v)+np.arange(len(ring)), right]
        v = np.vstack((v,ring))
        tri = np.vstack((tri, np.column_stack((old[:-1],new[:-1],old[1:])),
                         np.column_stack((old[1:],new[:-1],new[1:]))))
        old = new
    return v, tri


def _close_sockets(v, tri):
    # The neutral animation head has open sockets. Close only the known
    # loops so the opposite interior surface cannot show through.
    src, dst, order, first, count = _edges(tri, len(v))
    boundary = order[first[count == 1]]
    links = dict(zip(src[boundary].tolist(), dst[boundary].tolist()))
    if len(links) != len(boundary):
        return v, tri
    while links:
        start = i = next(iter(links))
        loop = []
        while i in links:
            loop.append(i)
            i = links.pop(i)
        if i != start:
            continue
        if len(loop) == 56:
            v, tri = _nape(v,tri,loop)
            continue
        edge = v[loop]
        center = edge.mean(axis=0)
        if (len(loop) == 32 and 2 < abs(center[0]) < 5 and 154 < center[1] < 157
                and center[2] > 6 and edge[:,2].min() > 5):
            # A low dome prevents a bright radial ridge at the socket rim.
            center[2] += .35
        else:
            continue
        patch = np.column_stack((loop, np.full(len(loop), len(v)), np.roll(loop, -1)))
        v = np.vstack((v, center))
        tri = np.vstack((tri, patch))
    return v, tri


def _bounded(delta, limit):
    length = np.linalg.norm(delta, axis=1, keepdims=True)
    return delta * (limit / np.maximum(length, limit))


def smooth(xyz, faces, rest=None, base_count=None):
    """Weld duplicate material seams and make one bounded Loop refinement.

    The face uses centimeters. Capping the displacement keeps the hairline
    and painted features in place, even on coarse triangles on the neck.
    """
    verts = np.asarray(xyz, np.float32).reshape(-1, 3)
    tri = np.asarray(faces, np.int32).reshape(-1, 3)
    if not len(tri):
        return verts, tri
    # Work out seam identity on the bind mesh. After animation the two
    # copies can differ slightly and break the eyelid and ear loops. Join
    # the lip strip only after finding those original closed boundaries.
    keys = verts if rest is None else rest
    _, unique, remap = np.unique(keys.round(4), axis=0, return_index=True, return_inverse=True)
    tri = remap.ravel()[tri].astype(np.int32)
    count = len(tri) if base_count is None else base_count
    v, closed = _close_sockets(verts[unique], tri[:count])
    tri = np.vstack((tri,closed[count:]))
    nv = len(v)
    src, dst, order, first, n = _edges(tri, nv)
    a, b = src[order[first]], dst[order[first]]

    # Smooth the old vertex ring. For a boundary, only slide along its
    # two neighboring edges, never towards the inside of a cutout.
    weight = np.bincount(np.r_[a,b], minlength=nv)
    sums = np.zeros_like(v)
    np.add.at(sums, a, v[b])
    np.add.at(sums, b, v[a])
    delta = (sums / weight.clip(1)[:,None] - v) * np.where(weight == 3, .5625, .375)[:,None]
    delta[weight < 3] = 0
    delta[np.r_[a[n != 2], b[n != 2]]] = 0
    p, q = a[n == 1], b[n == 1]
    slide = (v[q]-v[p]) * .125
    np.add.at(delta, p, slide)
    np.add.at(delta, q, -slide)
    # Preserve the authored facial landmarks. The lip join
    # still needs a short transition across its two tightly spaced rings.
    fit = np.zeros(len(v),np.float32)
    if rest is not None and base_count is not None:
        x,y,z = rest[unique].T
        oral = np.clip((2.95-np.abs(x))/.8,0,1)*np.clip((1.63-np.abs(y-148.35))/.65,0,1)
        fit[:len(unique)] = (np.clip((153.8-y)/1.6,0,1)*np.clip((y-141.)/2.,0,1)
                            * np.clip((z+2.)/3.,0,1)*(1.-oral))
        fit[:len(unique)] = np.maximum(fit[:len(unique)],upper_weight(rest[unique]))
    old = v + _bounded(delta, .115)*(1-fit[:,None])

    # Internal edge points use the two opposing corners. Boundary points
    # remain exactly on the previous edge, avoiding a strip of cracks.
    new = (v[a] + v[b]) * .5
    internal = n == 2
    opposite = tri[:,[2,0,1]].T.ravel()
    k = first[internal]
    near = v[opposite[order[k]]]
    far = v[opposite[order[k+1]]]
    new[internal] += _bounded((near + far - 2*new[internal]) * .125, .115)
    # Interpolate a cubic through each pair of retained endpoints,
    # using the tangent planes at the two ends of the edge. Restrict
    # the bulge to a small fraction of its length on tight folds.
    blend = np.minimum(fit[a],fit[b])
    use = internal & (blend>0)
    if use.any():
        normals = smoothed_normals(v,tri)
        u,w = a[use],b[use]
        start,end = normals[u],normals[w]
        edge = v[w]-v[u]
        offset = ((edge*end).sum(1)[:,None]*end -
                  (edge*start).sum(1)[:,None]*start)*.125
        limit = np.minimum(.085,.12*np.linalg.norm(edge,axis=1,keepdims=True))
        midpoints = (v[u]+v[w])*.5 + _bounded(offset,np.maximum(limit,1e-8))
        new[use] += blend[use,None]*(midpoints-new[use])
    mid = np.empty(len(order), np.int32)
    mid[order] = np.repeat(nv + np.arange(len(n), dtype=np.int32), n)
    ab, bc, ca = mid.reshape(3, -1)
    va, vb, vc = tri.T
    refined = np.concatenate((np.column_stack((va, ab, ca)),
                              np.column_stack((vb, bc, ab)),
                              np.column_stack((vc, ca, bc)),
                              np.column_stack((ab, bc, ca))))
    return np.vstack((old, new)).astype(np.float32), refined.astype(np.int32, copy=False)


def _unit(a):
    return a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-8)


def smoothed_normals(v, faces):
    """Angle-weighted normals plus a crease-aware smoothing pass.

    Narrow sliver triangles at the ear and lips must not dominate the
    shading. Adjacent triangles facing away from one another stay separate.
    """
    v = np.asarray(v, np.float32)
    f = np.asarray(faces, np.int32).reshape(-1, 3)
    a, b, c = v[f].transpose(1, 0, 2)
    ab, bc, ca = _unit(b-a), _unit(c-b), _unit(a-c)
    face = _unit(np.cross(ab, -ca))
    def angle(p, q):
        return np.arccos((-np.sum(p*q, axis=1)).clip(-1, 1))
    sums = np.zeros_like(v)
    for i, (p, q) in enumerate(((ab, ca), (bc, ab), (ca, bc))):
        np.add.at(sums, f[:,i], face * angle(p,q)[:,None])
    normal = _unit(sums)
    src = f.ravel()
    dst = f[:,[1,2,0]].ravel()
    # Smooth only gradually changing surfaces such as the temples, neck
    # and jaw. Fall off quickly across folds on the nose and outer ear.
    align = np.sum(normal[src]*normal[dst], axis=1)
    w = np.clip((align-.28)*1.8, 0, 1)[:,None]
    sums = 6 * normal
    np.add.at(sums, src, w * normal[dst])
    np.add.at(sums, dst, w * normal[src])
    return _unit(sums)
