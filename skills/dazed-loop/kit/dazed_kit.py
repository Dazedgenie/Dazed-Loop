"""Free Blender building blocks for dazed loop builders.

Everything here is Blender's own features (GPL, free) driven from Python, and
every function runs in background mode (`blender -b -P build.py`). Tested on
Blender 5.2.2 by `test_kit.py`.

Use it from a build script:

    import sys; sys.path.append(r"<this skill>/kit")
    import dazed_kit as kit

What it covers, by the four acceptance boxes:

- looks / silhouette: `plate_stack`, `plate_from_faces`, `shade_by_angle`
  give crisp hard-surface plates (separate stacked pieces, thickness, bevels,
  hardened normals) instead of one smooth-shaded skin that crumples.
- looks: `paint_regions` puts colour boundaries in the mesh (face-corner
  colours, hard edges), `bake_colours` bakes them to a texture when one is
  needed, `unwrap` uses Minimum Stretch.
- topology: `repair`, `remesh_chain` turn generated triangle soup into quads.
- deformation: `rigid_bind` for plates and mech parts, `weight_report` finds
  the unweighted vertices Blender's automatic weights leave behind,
  `rigify_human` makes a Rigify rig headless.
- every round: `round_step` wraps a round's build so its .blend copy, .glb,
  previews and `rounds.jsonl` line appear together or not at all (an old round
  is never overwritten), `fingerprint` hashes a mesh, and `frame_report` /
  `fit_camera` check and fix a camera's framing without rendering.
- every edit: `edit_step` wraps one small edit, prints a line saying whether
  the mesh is still closed and what changed, and undoes the edit if it broke
  something.

Blender 4.1 removed `mesh.use_auto_smooth` and `auto_smooth_angle`. A script
that sets them behind `hasattr` silently does nothing on 4.1+, and every face
then shades smooth across hard corners (the "crumpled facets"). Use
`shade_by_angle` instead.
"""
import math
import os
import sys

import bpy  # first: the PyPI bpy wheel only provides bmesh after bpy loads
import bmesh


# ---------------------------------------------------------------- helpers

def _active(ob):
    """Make `ob` the only selected, active object (needed by a few operators)."""
    vl = bpy.context.view_layer
    for o in vl.objects:
        o.select_set(False)
    if not ob.users_collection:
        bpy.context.scene.collection.objects.link(ob)
    ob.select_set(True)
    vl.objects.active = ob


def apply_modifiers(ob):
    """Bake every modifier into the mesh without operators. Custom normals
    (from Bevel harden normals and Weighted Normal) are kept."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
    old = ob.data
    ob.modifiers.clear()
    ob.data = me
    if old.users == 0:
        bpy.data.meshes.remove(old)
    return ob


# ---------------------------------------------------------------- shading

def shade_by_angle(ob, angle=30.0):
    """Smooth faces, but edges sharper than `angle` degrees (and open borders)
    stay hard. The 4.1+ replacement for auto smooth, done in bmesh so it needs
    no operator or viewport."""
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    lim = math.radians(angle)
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        if len(e.link_faces) != 2:
            e.smooth = False
        else:
            e.smooth = e.calc_face_angle(math.pi) <= lim
    bm.to_mesh(me)
    bm.free()
    me.update()
    return ob


def shade_flat(ob):
    """Every face flat: for faceted low-poly parts."""
    for p in ob.data.polygons:
        p.use_smooth = False
    return ob


def weighted_normals(ob, weight=50):
    """Weighted Normal modifier: big flat faces stay flat, bevels blend."""
    wn = ob.modifiers.new("WeightedNormal", 'WEIGHTED_NORMAL')
    wn.keep_sharp = True
    wn.use_face_influence = True
    wn.weight = weight
    return wn


# ---------------------------------------------------------------- hard surface

def plate_stack(ob, thickness, bevel=None, segments=2, angle=30.0, apply=True):
    """Turn a thin patch (a plate's outer surface, normals facing out) into a
    solid plate: Solidify with rim, Bevel with hardened normals, Weighted
    Normal. `bevel` defaults to a third of the thickness. With `apply` the
    stack is baked into the mesh (the gate and glTF read the real mesh)."""
    bevel = thickness / 3 if bevel is None else bevel
    shade_by_angle(ob, angle)
    so = ob.modifiers.new("Solidify", 'SOLIDIFY')
    so.thickness = thickness
    so.offset = -1.0           # grow inward, so the outer face stays on the sheet's outline
    so.use_even_offset = True
    so.use_rim = True
    so.use_rim_only = False
    so.use_quality_normals = True
    bv = ob.modifiers.new("Bevel", 'BEVEL')
    bv.width = bevel
    bv.segments = segments
    bv.limit_method = 'ANGLE'
    bv.angle_limit = math.radians(angle)
    bv.harden_normals = True
    bv.use_clamp_overlap = True
    bv.miter_outer = 'MITER_ARC'
    weighted_normals(ob)
    if apply:
        apply_modifiers(ob)
    return ob


def plate_from_faces(body, faces, name, thickness, layer=0, lift=None, gap=None, **kw):
    """Copy a set of the body's faces into a new plate object that sits
    `layer` steps above the skin, inset by `gap` so neighbours don't touch,
    then give it `plate_stack`. Call it once per plate, with a higher `layer`
    for plates that overlap the one below (shingles). `faces` is a list of
    face indices or a vertex group name (faces whose verts are all in it)."""
    me = body.data
    if isinstance(faces, str):
        gi = body.vertex_groups[faces].index
        inside = {v.index for v in me.vertices if any(g.group == gi and g.weight > 0.5 for g in v.groups)}
        faces = [p.index for p in me.polygons if all(v in inside for v in p.vertices)]
    keep = set(faces)
    if not keep:
        raise ValueError(f"plate {name}: no faces")
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.transform(body.matrix_world)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in keep], context='FACES')
    lift = thickness * 1.05 if lift is None else lift
    gap = thickness * 0.6 if gap is None else gap
    if gap > 0:
        bmesh.ops.inset_region(bm, faces=bm.faces[:], thickness=gap, use_boundary=True,
                               use_even_offset=True)
        # the inset ring hugs the edge; drop it so the plate shrinks inside its outline
        border = [f for f in bm.faces if any(len(e.link_faces) == 1 for e in f.edges)]
        bmesh.ops.delete(bm, geom=border, context='FACES')
    bm.normal_update()
    off = lift * (layer + 1)
    for v in bm.verts:
        v.co += v.normal * off
    new = bpy.data.meshes.new(name)
    bm.to_mesh(new)
    bm.free()
    ob = bpy.data.objects.new(name, new)
    (body.users_collection[0] if body.users_collection else bpy.context.scene.collection).objects.link(ob)
    return plate_stack(ob, thickness, **kw)


# ---------------------------------------------------------------- rigging

def rigid_bind(ob, armature, bone):
    """Whole object follows one bone at weight 1.0 (plates, mech parts, eyes):
    it can't crumple or stretch when the body bends."""
    ob.vertex_groups.clear()
    vg = ob.vertex_groups.new(name=bone)
    vg.add(range(len(ob.data.vertices)), 1.0, 'REPLACE')
    md = next((m for m in ob.modifiers if m.type == 'ARMATURE'), None) or ob.modifiers.new("Armature", 'ARMATURE')
    md.object = armature
    ob.parent = armature
    return ob


def weight_report(ob, max_influences=4):
    """Counts of skinning problems: vertices with no weight (Blender's
    automatic weights leave these on separate pieces and tiny meshes, and only
    warns), vertices with more influences than glTF/Godot keep, and vertex
    groups that name no bone. Treat any `unweighted` as a failed bind."""
    arm = next((m.object for m in ob.modifiers if m.type == 'ARMATURE' and m.object), None)
    bones = set(arm.data.bones.keys()) if arm else set()
    names = {g.index: g.name for g in ob.vertex_groups}
    unweighted = over = 0
    for v in ob.data.vertices:
        ws = [g for g in v.groups if g.weight > 1e-4 and (not bones or names[g.group] in bones)]
        if not ws:
            unweighted += 1
        if len(ws) > max_influences:
            over += 1
    stray = sorted(n for n in names.values() if bones and n not in bones)
    return {"verts": len(ob.data.vertices), "unweighted": unweighted,
            "over_influences": over, "groups_without_bone": stray}


def auto_weights(ob, armature):
    """Parent with Blender's automatic (bone heat) weights, then report.
    Raises if any vertex is left unweighted instead of shipping it."""
    _active(armature)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')
    rep = weight_report(ob)
    if rep["unweighted"]:
        raise RuntimeError(f"{ob.name}: {rep['unweighted']} vertices got no weight from bone heat; "
                           "join pieces, check scale, or use rigid_bind / a voxel skinner")
    return rep


def rigify_human(name="rig", location=(0, 0, 0)):
    """Add Rigify's human metarig and generate the rig, headless. Fit the
    metarig's bones to the body between the two steps by editing
    `metarig.data.edit_bones` (pass `fit=callable(metarig)` via rigify_from)."""
    return rigify_from(None, name, location)


def rigify_from(fit, name="rig", location=(0, 0, 0)):
    import addon_utils
    addon_utils.enable("rigify", default_set=True)
    bpy.ops.object.armature_human_metarig_add()
    meta = bpy.context.view_layer.objects.active
    meta.location = location
    if fit:
        bpy.ops.object.mode_set(mode='EDIT')
        fit(meta)
        bpy.ops.object.mode_set(mode='OBJECT')
    _active(meta)
    bpy.ops.pose.rigify_generate()
    rig = bpy.context.view_layer.objects.active
    rig.name = name
    return meta, rig


def deform_bones_only(rig):
    """Names of the deform bones (DEF- in Rigify). Export glTF with
    `export_def_bones=True` so Godot gets one clean skeleton, not two."""
    return [b.name for b in rig.data.bones if b.use_deform]


# ---------------------------------------------------------------- colour

def paint_regions(ob, colour_of_face, name="Col"):
    """Face-corner colour attribute: each face gets one flat colour, so a
    boundary between two colours is a crisp mesh edge, never a blur. Put an
    edge loop where the colour changes (white chest, black socks), then call
    this with `colour_of_face(polygon) -> (r, g, b, a)` in linear 0..1.
    glTF exports it as COLOR_0; Godot can use it directly or after
    `bake_colours`."""
    me = ob.data
    attr = me.color_attributes.get(name) or me.color_attributes.new(name, 'FLOAT_COLOR', 'CORNER')
    for p in me.polygons:
        c = colour_of_face(p)
        for li in p.loop_indices:
            attr.data[li].color = c
    me.color_attributes.active_color = attr
    _colour_material(ob, name)
    return attr


def _colour_material(ob, attr):
    mat = bpy.data.materials.get("dazed_vcol") or bpy.data.materials.new("dazed_vcol")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    col = next((n for n in nt.nodes if n.type == 'VERTEX_COLOR'), None) or nt.nodes.new("ShaderNodeVertexColor")
    col.layer_name = attr
    nt.links.new(col.outputs["Color"], bsdf.inputs["Base Color"])
    if not ob.data.materials:
        ob.data.materials.append(mat)
    return mat


def unwrap(ob, method='MINIMUM_STRETCH', seam_angle=None, margin=0.01):
    """UV unwrap headless. Minimum Stretch (Blender 4.3+) keeps islands even;
    mark seams first (edges with `edge.seam = True`, or `seam_angle` degrees
    marks every sharper edge). Falls back to ANGLE_BASED on older Blender."""
    if seam_angle is not None:
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        lim = math.radians(seam_angle)
        for e in bm.edges:
            if len(e.link_faces) == 2 and e.calc_face_angle(0) > lim:
                e.seam = True
        bm.to_mesh(ob.data)
        bm.free()
    if not ob.data.uv_layers:
        ob.data.uv_layers.new(name="UVMap")
    _active(ob)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    try:
        bpy.ops.uv.unwrap(method=method, margin=margin)
    except TypeError:
        bpy.ops.uv.unwrap(method='ANGLE_BASED', margin=margin)
    bpy.ops.uv.pack_islands(margin=margin, rotate=True)
    bpy.ops.object.mode_set(mode='OBJECT')
    return ob.data.uv_layers.active


def bake_colours(ob, path, size=1024, attr="Col", margin=8, supersample=2):
    """Bake the face-corner colours to a PNG with Cycles (no lights, no
    denoise), at `supersample` times the size then scaled down, so edges stay
    sharp but not jagged. Needs UVs (`unwrap`). The material is switched to
    the baked image afterwards."""
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 1
    big = size * supersample
    img = bpy.data.images.new(ob.name + "_col", big, big, alpha=False)
    mat = ob.data.materials[0] if ob.data.materials else _colour_material(ob, attr)
    nt = mat.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.nodes.active = tex
    _active(ob)
    bpy.ops.object.bake(type='DIFFUSE', pass_filter={'COLOR'}, margin=margin * supersample,
                        margin_type='EXTEND', use_clear=True)
    if supersample > 1:
        img.scale(size, size)
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return img


# ---------------------------------------------------------------- topology

def repair(ob, merge=1e-5, min_piece=0.0):
    """Clean generated or boolean meshes: merge doubles, drop loose verts and
    edges, drop pieces under `min_piece` of the vertex count, fill small holes,
    make normals consistent. Returns counts before and after."""
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    before = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=merge)
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context='VERTS')
    if min_piece > 0:
        seen, pieces = set(), []
        for v in bm.verts:
            if v in seen:
                continue
            stack, part = [v], []
            seen.add(v)
            while stack:
                a = stack.pop()
                part.append(a)
                for e in a.link_edges:
                    b = e.other_vert(a)
                    if b not in seen:
                        seen.add(b)
                        stack.append(b)
            pieces.append(part)
        cut = min_piece * len(bm.verts)
        small = [v for p in pieces if len(p) < cut for v in p]
        bmesh.ops.delete(bm, geom=small, context='VERTS')
    bmesh.ops.holes_fill(bm, edges=bm.edges, sides=8)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.update()
    return {"verts_before": before, "verts_after": len(me.vertices)}


def _quads(ob):
    return sum(1 for p in ob.data.polygons if len(p.vertices) == 4) / max(1, len(ob.data.polygons))


def remesh_chain(ob, target_faces=8000, voxel=None, seed=0, smooth=True):
    """Generated triangle soup to quads, free and headless: QuadriFlow;
    if it refuses (open or multi-piece mesh), voxel remesh to close it then
    QuadriFlow again (voxel size defaults to the longest side / 150, with
    fix poles on, then twice that); Decimate as the last resort. Voxel remesh loses thin
    parts (fingers, straps): rebuild those from a base or by script.
    The input is merged by distance first: an imported glTF splits vertices
    along its UV seams, and QuadriFlow then makes dozens of loose pieces.
    With `smooth` on, a QuadriFlow result is then relaxed onto the original
    surface by `flow_smooth` (straighter edge lines, no folded quads, same
    connections).
    Returns which step worked, the quad share and the smoothing numbers."""
    repair(ob, merge=1e-5)
    keep = ob.data.copy()
    _active(ob)

    def finish(res):
        if smooth and res["step"] != "decimate":
            res["smooth"] = flow_smooth(ob, keep)
        bpy.data.meshes.remove(keep)
        return res

    def quadriflow():
        try:
            r = bpy.ops.object.quadriflow_remesh(target_faces=target_faces, seed=seed,
                                                 use_mesh_symmetry=False, use_preserve_sharp=False,
                                                 use_preserve_boundary=False, smooth_normals=False)
        except RuntimeError:
            return False
        return 'FINISHED' in r and _quads(ob) > 0.9

    if quadriflow():
        return finish({"step": "quadriflow", "faces": len(ob.data.polygons), "quads": _quads(ob)})
    dims = ob.dimensions
    base = voxel or max(dims) / 150
    # The voxel operator, not the Remesh modifier: only it has "fix poles", and
    # without it QuadriFlow refuses most generated meshes after the voxel step
    # ("needs to be manifold..."). Thin sheets and fins can still leave a
    # surface it refuses, so a coarser voxel is tried next; tiny loose pieces
    # the voxel step leaves behind are dropped each time.
    for vs in (base, base * 2):
        ob.data = keep.copy()
        ob.data.remesh_voxel_size = vs
        ob.data.use_remesh_fix_poles = True
        _active(ob)
        bpy.ops.object.voxel_remesh()
        repair(ob, min_piece=0.01)
        if quadriflow():
            return finish({"step": "voxel+quadriflow", "voxel": vs, "faces": len(ob.data.polygons), "quads": _quads(ob)})
    ob.data = keep.copy()
    bpy.data.meshes.remove(keep)
    dm = ob.modifiers.new("Decimate", 'DECIMATE')
    dm.ratio = min(1.0, target_faces * 2 / max(1, len(ob.data.polygons)))
    apply_modifiers(ob)
    return {"step": "decimate", "faces": len(ob.data.polygons), "quads": _quads(ob)}


def flow_smooth(ob, target, iters=80):
    """Slide a quad mesh's vertices along `target` (an object or a mesh in the
    same space as `ob`) so edge lines run straight and evenly spaced, then
    snap them back onto the surface. Connections never change, so loops,
    poles and UV islands stay. Uses retopo_optimize from quad-retopology
    (MIT, vendored in kit/quad_retopology). On a 6k-quad body it takes about
    half a minute; edge wobble fell from 8.7 to 2.5 degrees. Returns the
    wobble and worst-quad numbers before and after."""
    import io, contextlib
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "quad_retopology")
    if here not in sys.path:
        sys.path.insert(0, here)
    import retopo_optimize
    made = None
    if isinstance(target, bpy.types.Mesh):
        made = bpy.data.objects.new("_flow_target", target)
        made.matrix_world = ob.matrix_world
        bpy.context.scene.collection.objects.link(made)
        target = made
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            hist = retopo_optimize.run(ob.name, target.name, iters=iters, label="flow",
                                       snapshot=False)
    finally:
        if made is not None:
            bpy.data.objects.remove(made)
    first, last = hist[0], hist[-1]
    return {"wobble": [round(first["E_curve_hf"], 6), round(last["E_curve_hf"], 6)],
            "sj_min": [round(first["sj_min"], 3), round(last["sj_min"], 3)]}



# ------------------------------------------------------- cameras, no render
# Measure what a camera sees before spending a render on it (idea from
# anomalyco/baku's camera.project / camera.fit).

def _points(ob, exact):
    if exact and ob.type == 'MESH':
        dg = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        mw = ob.matrix_world
        pts = [mw @ v.co for v in me.vertices]
        ev.to_mesh_clear()
        return pts
    from mathutils import Vector
    return [ob.matrix_world @ Vector(c) for c in ob.bound_box]


def frame_report(objects, camera=None, exact=False, scene=None):
    """Where each object lands in `camera`'s frame, without rendering.

    `objects` are objects or names. Bounding-box corners by default (a looser
    box); `exact=True` uses the evaluated mesh's own vertices. Each row has
    `in_frame`, `pixels` [x0, y0, x1, y1] from the top left at the scene's
    render size, `frame_coverage` (share of the frame its box covers, clipped
    to the frame), `cropped` (the frame edges it crosses) and `behind` (some
    of it is behind the camera). The last row, "ALL", is every object together.
    """
    from bpy_extras.object_utils import world_to_camera_view
    scene = scene or bpy.context.scene
    camera = camera or scene.camera
    if isinstance(camera, str):
        camera = bpy.data.objects[camera]
    bpy.context.view_layer.update()
    r = scene.render
    w = r.resolution_x * r.resolution_percentage / 100
    h = r.resolution_y * r.resolution_percentage / 100
    obs = [bpy.data.objects[o] if isinstance(o, str) else o for o in objects]

    def row(name, pts):
        ndc = [world_to_camera_view(scene, camera, p) for p in pts]
        front = [c for c in ndc if c.z > 0]
        res = {"name": name, "behind": len(front) < len(ndc)}
        if not front:
            res.update(in_frame=False, pixels=None, frame_coverage=0.0, cropped=[])
            return res
        x0 = min(c.x for c in front); x1 = max(c.x for c in front)
        y0 = min(c.y for c in front); y1 = max(c.y for c in front)
        cropped = [e for e, hit in (("left", x0 < 0), ("right", x1 > 1),
                                    ("bottom", y0 < 0), ("top", y1 > 1)) if hit]
        cx = max(0.0, min(1.0, x1) - max(0.0, x0))
        cy = max(0.0, min(1.0, y1) - max(0.0, y0))
        res.update(in_frame=cx > 0 and cy > 0,
                   pixels=[round(x0 * w, 1), round((1 - y1) * h, 1),
                           round(x1 * w, 1), round((1 - y0) * h, 1)],
                   frame_coverage=round(cx * cy, 4), cropped=cropped)
        return res

    rows, every = [], []
    for ob in obs:
        pts = _points(ob, exact)
        every += pts
        rows.append(row(ob.name, pts))
    rows.append(row("ALL", every))
    return rows


def fit_camera(objects, camera=None, fill=0.8, exact=False, scene=None):
    """Move `camera` along its own view direction (orthographic: also set its
    scale) so `objects` are centred and their larger side fills `fill` of the
    frame. The camera's rotation is kept, so aim it first. Returns the new
    frame_report row for all objects."""
    from mathutils import Vector
    scene = scene or bpy.context.scene
    camera = camera or scene.camera
    if isinstance(camera, str):
        camera = bpy.data.objects[camera]
    obs = [bpy.data.objects[o] if isinstance(o, str) else o for o in objects]
    pts = [p for ob in obs for p in _points(ob, exact)]
    bpy.context.view_layer.update()
    rot = camera.matrix_world.to_3x3().normalized()
    right, up, back = rot.col[0], rot.col[1], rot.col[2]
    r = scene.render
    aspect = (r.resolution_x * r.pixel_aspect_x) / max(1e-9, r.resolution_y * r.pixel_aspect_y)
    cam = camera.data
    # camera space extents around the box centre
    xs = [p.dot(right) for p in pts]; ys = [p.dot(up) for p in pts]; zs = [p.dot(back) for p in pts]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    half_w, half_h = (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2
    if cam.type == 'ORTHO':
        # ortho_scale spans the larger render side
        need_w = 2 * half_w / fill
        need_h = 2 * half_h / fill
        cam.ortho_scale = max(need_w, need_h * aspect) if aspect >= 1 else max(need_w / aspect, need_h)
        depth = max(zs) + max(half_w, half_h) * 4 + cam.clip_start
        camera.location = right * cx + up * cy + back * depth
        cam.clip_end = max(cam.clip_end, depth - min(zs) + 1)
    else:
        # fov of the larger side; half-angle tangents for each side
        sensor = cam.sensor_width if cam.sensor_fit in ('AUTO', 'HORIZONTAL') or aspect >= 1 else cam.sensor_height
        tan_big = sensor / (2 * cam.lens)
        tan_x, tan_y = (tan_big, tan_big / aspect) if aspect >= 1 else (tan_big * aspect, tan_big)
        dist = 0.0
        for p in pts:  # each point must sit inside the fill box
            dx, dy, dz = abs(p.dot(right) - cx), abs(p.dot(up) - cy), p.dot(back)
            dist = max(dist, dz + dx / (tan_x * fill), dz + dy / (tan_y * fill))
        camera.location = right * cx + up * cy + back * dist
        cam.clip_end = max(cam.clip_end, dist - min(zs) + 1)
    bpy.context.view_layer.update()
    return frame_report(obs, camera, exact=exact, scene=scene)[-1]


# ------------------------------------------------------------ round steps
# One call per round: save a fresh .blend copy, export the .glb, render a
# quick preview and add a line to the round log, and publish none of it if
# the build fails (idea from anomalyco/baku's script.run `post` and rollback).

def fingerprint(ob):
    """A short hash of a mesh's vertex positions (to 0.01 mm) and face order:
    the mesh fingerprint the house rules ask for."""
    import hashlib, array
    me = ob.data
    co = array.array('f', [0.0]) * (len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    loops = array.array('i', [0]) * len(me.loops)
    me.loops.foreach_get("vertex_index", loops)
    h = hashlib.sha256()
    h.update(array.array('i', (round(c * 1e5) for c in co)).tobytes())
    h.update(loops.tobytes())
    return h.hexdigest()[:16]


def _tris(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


# ------------------------------------------------------------- edit steps
# One small edit at a time: check the meshes straight after it, print one line,
# and put everything back if the edit broke something.

def mesh_state(ob):
    """What `edit_step` checks, measured on the mesh with its modifiers on:
    triangles, open edges, edges shared by three or more faces, edges whose two
    faces point opposite ways, zero-area faces, broken coordinates, volume and
    size (both in world units), and `near`, a world point on the first bad edge."""
    import numpy as np
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        nv, ne, nl, npoly = len(me.vertices), len(me.edges), len(me.loops), len(me.polygons)
        co = np.empty(nv * 3, np.float32); me.vertices.foreach_get("co", co)
        ends = np.empty(ne * 2, np.int32); me.edges.foreach_get("vertices", ends)
        lv = np.empty(nl, np.int32); me.loops.foreach_get("vertex_index", lv)
        le = np.empty(nl, np.int32); me.loops.foreach_get("edge_index", le)
        area = np.empty(npoly, np.float32); me.polygons.foreach_get("area", area)
        me.calc_loop_triangles()
        tri = np.empty(len(me.loop_triangles) * 3, np.int32)
        me.loop_triangles.foreach_get("vertices", tri)
    finally:
        ev.to_mesh_clear()
    m = np.array(ob.matrix_world, dtype=np.float64)
    co = co.reshape(-1, 3).astype(np.float64) @ m[:3, :3].T + m[:3, 3]
    ends, tri = ends.reshape(-1, 2), tri.reshape(-1, 3)
    good = np.isfinite(co).all(1)
    faces = np.bincount(le, minlength=ne)
    # +1 where a face runs along the edge, -1 against it: a sound pair cancels out
    turn = np.bincount(le, np.where(lv == ends[le, 0], 1, -1), minlength=ne)
    open_, crowded, flipped = faces == 1, faces > 2, (faces == 2) & (turn != 0)
    st = {"tris": len(tri), "open": int(open_.sum()), "crowded": int(crowded.sum()),
          "flipped": int(flipped.sum()), "flat": int((area < 1e-12).sum()),
          "broken": int((~good).sum()), "volume": 0.0, "size": (0.0, 0.0, 0.0), "near": None}
    if good.all() and nv:
        st["size"] = tuple(round(float(v), 4) for v in np.ptp(co, axis=0))
        c = co - co.mean(0)
        a, b, d = (c[tri[:, i]] for i in range(3))
        st["volume"] = float(np.einsum('ij,ij->i', a, np.cross(b, d)).sum() / 6)
        if np.linalg.det(m[:3, :3]) < 0:
            st["volume"] *= -1  # mirrored by its scale: exporters turn the faces back
    bad = np.flatnonzero(open_ | crowded | flipped)
    if len(bad):
        st["near"] = tuple(round(float(v), 3) for v in co[ends[bad[0]]].mean(0))
    st["closed"] = bool(len(tri)) and not (st["open"] or st["crowded"])
    return st


class EditRejected(RuntimeError):
    """An `edit_step` left a mesh worse than it found it, and was undone."""


class edit_step:
    """Wrap one small edit: check it straight away, undo it if it broke something.

        with kit.edit_step("cut the keyhole", lock):
            cut_keyhole(lock)

    It prints one line, so a builder knows after every edit what the mesh is:

        OK    cut the keyhole: lock closed, 188 tris (was 60), volume 0.000969 ...
        UNDONE cut the keyhole: lock: 14 open edges (was 0), near (0.0, -0.22, 0.3)

    `objects` (one object, a list, or None for any) are the meshes the edit may
    change. An edit is rejected when one of them ends up empty, or with more
    open edges, crowded edges (three or more faces), flipped faces, zero-area
    faces or broken coordinates than before, or turns inside out. A mesh that
    already had faults is only held to not getting worse; a new mesh has to be
    clean. When `objects` is given, changing the shape or place of any other
    mesh, or deleting it, is rejected too. Pass `allow=("open",)` for an edit
    that is meant to leave open edges (cloth, a cut neck); any of "open",
    "crowded", "flipped", "flat" can be allowed.

    A rejected edit, or one that raises, puts back every mesh object in the
    scene (shape, UVs, weights, modifiers, place, parent) and removes objects
    the edit added. It does not put back armatures, materials' own settings or
    files on disk. Then it raises `EditRejected` (or the edit's own error);
    `strict=False` keeps going after a rejected edit, with `es.ok` False.

    After an undo, look objects up again by name (`bpy.data.objects["lock"]`):
    the old Python references are dead. `log` names a .jsonl file for one line
    per edit.
    """

    FAULTS = (("open", "open edges"), ("crowded", "edges with 3+ faces"),
              ("flipped", "flipped edges"), ("flat", "zero-area faces"))

    def __init__(self, label, objects=None, allow=(), strict=True, log=None):
        if isinstance(objects, bpy.types.Object):
            objects = [objects]
        self.label = label
        self.names = None if objects is None else {o.name for o in objects}
        self.allow = {allow} if isinstance(allow, str) else set(allow)
        unknown = self.allow - {k for k, _ in self.FAULTS}
        if unknown:
            raise ValueError(f"allow: unknown {sorted(unknown)}")
        self.strict, self.log = strict, log
        self.ok, self.line, self.after = None, "", {}

    @staticmethod
    def _object_mode():
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

    @staticmethod
    def _meshes():
        return [o for o in bpy.context.scene.objects if o.type == 'MESH']

    @staticmethod
    def _mark(ob):
        return fingerprint(ob), tuple(round(v, 6) for row in ob.matrix_world for v in row)

    def __enter__(self):
        import time
        self.t0 = time.perf_counter()
        self._object_mode()
        bpy.context.view_layer.update()
        obs = self._meshes()
        self.before = {o.name: mesh_state(o) for o in obs
                       if self.names is None or o.name in self.names}
        self.marks = {o.name: self._mark(o) for o in obs}
        self.had = {o.name for o in bpy.data.objects}
        self.had_mesh = {m.name for m in bpy.data.meshes}
        active = bpy.context.view_layer.objects.active
        self.active = active.name if active else None
        self.selected = {o.name for o in obs if o.select_get()}
        self.keep, copies = [], {}
        for o in obs:
            me = o.data
            if me.name not in copies:  # objects that share a mesh still share it after an undo
                copies[me.name] = me.copy()
                copies[me.name].name = "_edit_keep"
                copies[me.name].use_fake_user = True
            dup = o.copy()
            dup.name = "_edit_keep"
            dup.data = copies[me.name]
            dup.use_fake_user = True
            self.keep.append((o.name, me.name, me.use_fake_user, o.use_fake_user, dup,
                              [c.name for c in o.users_collection],
                              [c.name for c in o.children]))
        self.copies = copies
        return self

    def _problems(self):
        out, now = [], {o.name: o for o in self._meshes()}
        for name, ob in now.items():
            if self.names is not None and name in self.marks and name not in self.names:
                if self._mark(ob) != self.marks[name]:
                    out.append(f"{name}: changed, but this edit was not meant to touch it")
                continue
            st, was = mesh_state(ob), self.before.get(name)
            self.after[name] = st
            if st["broken"]:
                out.append(f"{name}: {st['broken']} vertices with broken coordinates")
                continue
            if not st["tris"] and (was is None or was["tris"]):
                out.append(f"{name}: no faces left" if was else f"{name}: has no faces")
                continue
            for key, words in self.FAULTS:
                base = was[key] if was else 0
                if st[key] > base and key not in self.allow:
                    near = f", near {st['near']}" if key != "flat" and st["near"] else ""
                    out.append(f"{name}: {st[key]} {words} (was {base}){near}")
            if st["closed"] and st["volume"] < 0 and not (was and was["closed"] and was["volume"] < 0):
                out.append(f"{name}: inside out")
        gone = set(self.marks) - set(now)
        if self.names is not None:
            out += [f"{n}: deleted, but this edit was not meant to touch it"
                    for n in sorted(gone - self.names)]
        return out

    def _undo(self):
        for o in list(bpy.data.objects):
            if o.name not in self.had and not o.name.startswith("_edit_keep"):
                bpy.data.objects.remove(o)
        for name, _, _, fake, dup, cols, _ in self.keep:
            old = bpy.data.objects.get(name)
            if old is not None:
                old.user_remap(dup)  # collections, parents and modifier targets follow
                bpy.data.objects.remove(old)
            dup.name = name
            dup.use_fake_user = fake
            for c in cols:
                col = bpy.data.collections.get(c) or bpy.context.scene.collection
                if dup.name not in col.objects:
                    col.objects.link(dup)
        for name, *_, kids in self.keep:  # children of a deleted object lost their parent
            for k in kids:
                kid = bpy.data.objects.get(k)
                if kid is not None and kid.parent is None:
                    kid.parent = bpy.data.objects[name]
        fakes = {k[1]: k[2] for k in self.keep}
        for name, copy in self.copies.items():
            old = bpy.data.meshes.get(name)
            if old is not None:
                old.user_remap(copy)
                bpy.data.meshes.remove(old)
            copy.name = name
            copy.use_fake_user = fakes[name]
        for me in list(bpy.data.meshes):
            if me.name not in self.had_mesh and not me.users:
                bpy.data.meshes.remove(me)
        vl = bpy.context.view_layer
        for o in vl.objects:
            o.select_set(o.name in self.selected)
        vl.objects.active = vl.objects.get(self.active) if self.active else None
        vl.update()

    def _forget(self):
        for k in self.keep:
            bpy.data.objects.remove(k[4])
        for me in self.copies.values():
            bpy.data.meshes.remove(me)

    def _summary(self):
        parts, same = [], 0
        for name, st in self.after.items():
            was = self.before.get(name)
            ob = bpy.data.objects[name]
            if name in self.marks and self._mark(ob) == self.marks[name] and st == was:
                same += 1
                continue
            shape = "closed" if st["closed"] else f"{st['open']} open edges"
            tris = f"{st['tris']:,} tris" + (f" (was {was['tris']:,})" if was else " (new)")
            vol = ""  # an open mesh has no volume worth reading
            if st["closed"]:
                vol = f"volume {st['volume']:.3g}, "
                if was and was["closed"]:
                    vol = f"volume {st['volume']:.3g} (was {was['volume']:.3g}), "
            parts.append(f"{name} {shape}, {tris}, {vol}size " +
                         " x ".join(f"{v:.3g}" for v in st["size"]))
        parts += [f"{n} deleted" for n in self.before if n not in self.after]
        if not parts:
            parts = ["nothing changed"]
        elif same:
            parts.append(f"{same} unchanged")
        return "; ".join(parts)

    def __exit__(self, kind, err, tb):
        import json, time
        problems = []
        try:
            self._object_mode()
            bpy.context.view_layer.update()
            if kind is None:
                problems = self._problems()
        except Exception as e:  # a mesh too broken to measure is a failed edit too
            problems = [f"could not check the result: {type(e).__name__}: {e}"]
        self.ok = kind is None and not problems
        if self.ok:
            self.line = f"OK    {self.label}: {self._summary()}"
            self._forget()
        else:
            why = "; ".join(problems) if kind is None else f"{kind.__name__}: {err}"
            self.line = f"UNDONE {self.label}: {why}"
            self._undo()
        secs = round(time.perf_counter() - self.t0, 3)
        print(self.line, flush=True)
        if self.log:
            with open(self.log, "a", encoding="utf-8") as f:
                f.write(json.dumps({"edit": self.label, "ok": self.ok, "line": self.line,
                                    "seconds": secs}) + "\n")
        if problems and self.strict:
            raise EditRejected(self.line)
        return False  # the edit's own error carries on up


def preview_views(path_stem, objects=None, size=512, engine='CYCLES', samples=8,
                  views=(("front", 0), ("side", 90), ("back", 180), ("three_quarter", 45))):
    """Render orthographic previews of `objects` (default: every mesh) from
    each (name, yaw in degrees) with a fitted camera and a plain sun, then
    remove the camera and light and put the render settings back. Front looks
    along +Y (the model faces -Y). Returns the image paths."""
    from mathutils import Euler
    sc = bpy.context.scene
    obs = objects or [o for o in sc.objects if o.type == 'MESH' and o.visible_get()]
    r = sc.render
    keep = (r.engine, r.resolution_x, r.resolution_y, r.resolution_percentage, r.filepath,
            sc.camera, r.film_transparent, r.use_persistent_data)
    keep_samples = sc.cycles.samples if hasattr(sc, "cycles") else None
    cam = bpy.data.objects.new("_preview_cam", bpy.data.cameras.new("_preview_cam"))
    cam.data.type = 'ORTHO'
    sun = bpy.data.objects.new("_preview_sun", bpy.data.lights.new("_preview_sun", 'SUN'))
    sun.data.energy = 3.0
    sun.rotation_euler = Euler((math.radians(50), 0, math.radians(30)))
    sc.collection.objects.link(cam); sc.collection.objects.link(sun)
    made_world = sc.world is None
    if made_world:
        sc.world = bpy.data.worlds.new("_preview_world")
        sc.world.color = (0.4, 0.4, 0.4)
    out = []
    try:
        r.engine = engine
        if engine == 'CYCLES':
            sc.cycles.samples = samples
            sc.cycles.device = 'CPU'
        r.resolution_x = r.resolution_y = size
        r.resolution_percentage = 100
        r.film_transparent = False
        r.use_persistent_data = True  # keep the scene loaded from view to view
        sc.camera = cam
        for name, yaw in views:
            cam.rotation_euler = Euler((math.radians(90), 0, math.radians(yaw)))
            fit_camera(obs, cam, fill=0.85)
            r.filepath = f"{path_stem}_{name}.png"
            bpy.ops.render.render(write_still=True)
            out.append(r.filepath)
    finally:
        (r.engine, r.resolution_x, r.resolution_y, r.resolution_percentage, r.filepath,
         sc.camera, r.film_transparent, r.use_persistent_data) = keep
        if keep_samples is not None:
            sc.cycles.samples = keep_samples
        bpy.data.objects.remove(cam); bpy.data.objects.remove(sun)
        if made_world:
            bpy.data.worlds.remove(sc.world)
    return out


class round_step:
    """Wrap one round's build so its outputs appear all at once or not at all.

        with kit.round_step(".model-loop", 3, rationale="thicker shins") as rs:
            build()                       # the builder's code
            rs.path("notes.json")         # put any extra file of the round here

    On success it saves `round_3/model.blend` (a copy), exports
    `round_3/model.glb`, renders `round_3/preview_<view>.png`, then moves the
    whole folder into place in one rename and adds a line to `rounds.jsonl`
    (round, rationale, files, triangles and fingerprint per mesh, seconds).
    A round folder that already exists is refused: use a new round number, so
    an old round is never overwritten. If the build raises, the half-made
    folder is deleted, the last good round is untouched, a failed line is
    logged, and the error is raised again. Pass `preview=False`,
    `glb=False` or `blend=False` to skip a step; `glb_kwargs` go to the glTF
    exporter.
    """

    def __init__(self, out_dir, round_n, rationale="", log="rounds.jsonl", blend=True,
                 glb=True, preview=True, preview_kwargs=None, glb_kwargs=None):
        self.out_dir = os.path.abspath(out_dir)
        self.round_n = round_n
        self.rationale = rationale
        self.log = os.path.join(self.out_dir, log)
        self.final = os.path.join(self.out_dir, f"round_{round_n}")
        self.tmp = os.path.join(self.out_dir, f".round_{round_n}.partial")
        self.blend, self.glb, self.preview = blend, glb, preview
        self.preview_kwargs = preview_kwargs or {}
        self.glb_kwargs = glb_kwargs or {}
        self.entry = None

    def path(self, name):
        """Where to write an extra file of this round (published with it)."""
        p = os.path.join(self.tmp, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        return p

    def __enter__(self):
        import shutil, time
        if os.path.exists(self.final):
            raise FileExistsError(f"{self.final} exists: use a new round number")
        os.makedirs(self.out_dir, exist_ok=True)
        if os.path.exists(self.tmp):
            shutil.rmtree(self.tmp)  # left by a crashed run
        os.makedirs(self.tmp)
        self.t0 = time.perf_counter()
        return self

    def _write_log(self, entry):
        import json
        with open(self.log, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        self.entry = entry

    def __exit__(self, kind, err, tb):
        import shutil, time, datetime
        entry = {"round": self.round_n, "rationale": self.rationale,
                 "time": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                 "blender": bpy.app.version_string}
        post_error = None
        if kind is None:
            try:
                self._publish(entry)
            except Exception as e:  # a failed save, export or preview fails the round too
                post_error = e
            else:
                entry["ok"] = True
                entry["seconds"] = round(time.perf_counter() - self.t0, 2)
                self._write_log(entry)
                return False
        shutil.rmtree(self.tmp, ignore_errors=True)
        bad = post_error or err
        entry.update(ok=False, error=f"{type(bad).__name__}: {bad}",
                     seconds=round(time.perf_counter() - self.t0, 2))
        entry.pop("meshes", None); entry.pop("tris", None)
        self._write_log(entry)
        if post_error is not None:
            raise post_error
        return False  # the build's own error carries on up

    def _publish(self, entry):
        meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
        if self.blend:
            bpy.ops.wm.save_as_mainfile(filepath=os.path.join(self.tmp, "model.blend"), copy=True)
        if self.glb:
            bpy.ops.export_scene.gltf(filepath=os.path.join(self.tmp, "model.glb"),
                                      export_format='GLB', **self.glb_kwargs)
        if self.preview and meshes:
            preview_views(os.path.join(self.tmp, "preview"), **self.preview_kwargs)
        entry["meshes"] = {o.name: {"tris": _tris(o), "fingerprint": fingerprint(o)} for o in meshes}
        entry["tris"] = sum(m["tris"] for m in entry["meshes"].values())
        files = []
        for root, _, names in os.walk(self.tmp):
            files += [os.path.relpath(os.path.join(root, n), self.tmp) for n in names]
        os.replace(self.tmp, self.final)
        entry["files"] = sorted(os.path.join(self.final, f) for f in files)
