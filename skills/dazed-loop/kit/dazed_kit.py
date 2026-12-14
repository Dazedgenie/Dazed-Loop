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

