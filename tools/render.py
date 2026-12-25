"""Path traced studio stills of the model, from the same data the viewer draws.

    ~/Applications/Blender.app/Contents/MacOS/Blender -b -P tools/render.py -- [side left front rear three back] [--samples 128] [--out renders]

A view named t<n> uses the calibrated camera of frame n of the maker's 360 degree turntable
(tools/fit_turntable.py), for comparing like with like. Needs cad/model.py to have been run."""

import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "godot" / "assets"
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def option(name, default):
    if name in args:
        i = args.index(name)
        value = args[i + 1]
        del args[i:i + 2]
        return value
    return default


SAMPLES = int(option("--samples", 128))
OUT = Path(option("--out", str(ROOT / "renders"))).resolve()
SCALE = float(option("--scale", 1.0))
VIEWS = args or ["side", "front", "rear", "three", "back", "left"]

data = json.loads((ASSETS / "bike.json").read_text())
blob = (ASSETS / "bike.bin").read_bytes()
FINISHES = data["meta"]["finishes"]
TYRES = {}


def block(entry, kind):
    return np.frombuffer(blob, kind, entry[1], entry[0])


def linear(c):
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]


def material(finish, colour):
    name = f"{finish} {[round(c, 3) for c in colour]}"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    f = FINISHES[finish]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nodes, links = m.node_tree.nodes, m.node_tree.links
    p = nodes["Principled BSDF"]
    base = (*linear(colour), 1)
    p.inputs["Base Color"].default_value = base
    p.inputs["Metallic"].default_value = f["metal"]
    p.inputs["Roughness"].default_value = f["rough"]
    p.inputs["Specular IOR Level"].default_value = f["spec"]
    p.inputs["Coat Weight"].default_value = f["coat"]
    p.inputs["Coat Roughness"].default_value = f["coat_rough"]
    if f["alpha"] < 1:  # glass: tinted and transparent
        p.inputs["Transmission Weight"].default_value = 1.0
        tint = 1 - f["alpha"]
        p.inputs["Base Color"].default_value = (*[tint + (1 - tint) * c * 0.5 for c in linear(colour)], 1)
        p.inputs["IOR"].default_value = 1.45
    where = nodes.new("ShaderNodeNewGeometry").outputs["Position"]

    def noise(size, detail):
        n = nodes.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = 1000.0 / size
        n.inputs["Detail"].default_value = detail
        links.new(where, n.inputs["Vector"])
        return n.outputs["Fac"]

    bevel = nodes.new("ShaderNodeBevel")  # rounds edges as light sees them
    bevel.samples = 4
    bevel.inputs["Radius"].default_value = 0.0009
    normal = bevel.outputs["Normal"]
    if f["depth"]:
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Distance"].default_value = f["depth"] / 1000
        bump.inputs["Strength"].default_value = 1.0
        links.new(noise(f["grain"], 2.0), bump.inputs["Height"])
        links.new(normal, bump.inputs["Normal"])
        normal = bump.outputs["Normal"]
    links.new(normal, p.inputs["Normal"])
    if f["wear"]:
        span = nodes.new("ShaderNodeMapRange")
        span.inputs["From Min"].default_value, span.inputs["From Max"].default_value = 0.3, 0.7
        span.inputs["To Min"].default_value = max(f["rough"] - f["wear"], 0.01)
        span.inputs["To Max"].default_value = min(f["rough"] + f["wear"], 1.0)
        links.new(noise(70.0, 4.0), span.inputs["Value"])
        links.new(span.outputs["Result"], p.inputs["Roughness"])
    if f["camo"] and (ASSETS / "camo.png").exists():
        picture = nodes.new("ShaderNodeTexImage")
        picture.image = bpy.data.images.load(str(ASSETS / "camo.png"), check_existing=True)
        picture.extension = "CLIP"
        mix = nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs["A"].default_value = base
        links.new(picture.outputs["Alpha"], mix.inputs["Factor"])
        links.new(picture.outputs["Color"], mix.inputs["B"])
        links.new(mix.outputs["Result"], p.inputs["Base Color"])
    return m


def build_maker():
    """The maker's own model (tools/maker_model.py) as imported faces +Y; the studio wants it facing +X."""
    bpy.ops.import_scene.gltf(filepath=str(ASSETS / "maker.glb"))
    for ob in bpy.context.selected_objects:
        if ob.parent is None:
            ob.matrix_world = Matrix.Rotation(math.radians(-90), 4, "Z") @ ob.matrix_world


def build_bike():
    """Godot axes (x right, y up, z back) back to bike axes (x forward, y left, z up), metres."""
    if (ASSETS / "maker.glb").exists():
        return build_maker()
    to_bike = np.array([[0, 0, -1], [-1, 0, 0], [0, 1, 0]], float)
    meshes = {}
    for inst in data["instances"]:
        hidden = inst["loose"] or (inst["group"] in ("engine", "transmission") and not inst["cut"])
        if hidden:
            continue
        key = (inst["mesh"], inst["finish"], tuple(inst["colour"]))
        if key not in meshes:
            entry = data["meshes"][inst["mesh"]]
            v = block(entry["v"], "<f4").reshape(-1, 3)
            n = block(entry["n"], "<f4").reshape(-1, 3)
            t = block(entry["i"], "<i4").reshape(-1, 3)[:, [0, 2, 1]]
            mesh = bpy.data.meshes.new(inst["name"])
            mesh.from_pydata((v @ to_bike.T).tolist(), [], t.tolist())
            mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
            mesh.normals_split_custom_set_from_vertices((n @ to_bike.T).tolist())
            if "uv" in entry and len(mesh.loops) == t.size:
                uv = block(entry["uv"], "<f4").reshape(-1, 2)
                layer = mesh.uv_layers.new()
                corner = uv[t.ravel()].copy()
                corner[:, 1] = 1 - corner[:, 1]
                layer.data.foreach_set("uv", corner.ravel())
            mesh.materials.append(material(inst["finish"], inst["colour"]))
            meshes[key] = mesh
        ob = bpy.data.objects.new(inst["name"], meshes[key])
        b = np.array(inst["basis"], float).reshape(3, 3).T
        rotation = to_bike @ b @ to_bike.T
        world = Matrix(rotation.tolist()).to_4x4()
        world.translation = Vector((to_bike @ np.array(inst["at"], float)).tolist())
        ob.matrix_world = world
        bpy.context.collection.objects.link(ob)


def area_light(name, at, size, power, colour=(1, 1, 1)):
    light = bpy.data.lights.new(name, "AREA")
    light.shape = "RECTANGLE"
    light.size, light.size_y = size
    light.energy = power
    light.color = colour
    ob = bpy.data.objects.new(name, light)
    ob.location = at
    ob.rotation_euler = (Vector((0.75, 0, 0.55)) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(ob)
    return ob


def build_studio():
    scene = bpy.context.scene
    world = bpy.data.worlds.new("studio")
    scene.world = world
    world.use_nodes = True
    nodes, links = world.node_tree.nodes, world.node_tree.links
    background = nodes["Background"]
    coords = nodes.new("ShaderNodeTexCoord")
    z = nodes.new("ShaderNodeSeparateXYZ")
    links.new(coords.outputs["Generated"], z.inputs[0])
    ramp = nodes.new("ShaderNodeValToRGB")
    remap = nodes.new("ShaderNodeMapRange")
    remap.inputs["From Min"].default_value = -1
    links.new(z.outputs["Z"], remap.inputs["Value"])
    links.new(remap.outputs["Result"], ramp.inputs["Fac"])
    stops = ramp.color_ramp.elements
    stops[0].position, stops[0].color = 0.30, (0.10, 0.095, 0.09, 1)
    stops[1].position, stops[1].color = 0.49, (0.30, 0.30, 0.30, 1)
    for at, c in ((0.53, 0.95), (0.62, 0.55), (0.80, 0.32), (1.0, 0.75)):
        e = stops.new(at)
        e.color = (c, c, c * 1.02, 1)
    links.new(ramp.outputs["Color"], background.inputs["Color"])
    background.inputs["Strength"].default_value = 0.75

    area_light("top", (0.7, -0.3, 3.4), (3.2, 1.6), 55)
    area_light("key", (3.2, -2.6, 2.0), (1.4, 1.8), 50, (1.0, 0.97, 0.93))
    area_light("fill", (-2.2, -3.0, 1.0), (2.0, 1.0), 22, (0.93, 0.96, 1.0))
    area_light("strip", (0.7, -3.2, 2.3), (3.5, 0.25), 18)
    area_light("left key", (-0.5, 3.0, 2.2), (2.2, 1.4), 40)
    area_light("rim", (-2.8, 1.2, 1.8), (0.4, 2.0), 30)
    area_light("front", (4.2, 0.8, 1.3), (0.8, 1.2), 20)

    bpy.ops.mesh.primitive_plane_add(size=30, location=(0.75, 0, -0.0005))
    floor = bpy.context.object
    floor.is_shadow_catcher = True

    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    try:
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        scene.cycles.device = "GPU"
    except Exception as error:
        print("no GPU:", error)
    scene.cycles.samples = SAMPLES
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.012
    scene.cycles.use_denoising = True
    scene.cycles.filter_width = 1.2
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.25


def camera_for(view):
    scene = bpy.context.scene
    cam = bpy.data.cameras.new(view)
    ob = bpy.data.objects.new(view, cam)
    bpy.context.collection.objects.link(ob)
    scene.camera = ob
    width, height = 1920, 1080

    def aim(at, target):
        ob.location = at
        ob.rotation_euler = (Vector(target) - Vector(at)).to_track_quat("-Z", "Y").to_euler()

    if view in ("side", "left"):
        # framed like the official side picture: 0.5695 pixels per mm, rear axle at pixel (545, 770)
        ppm, rr = 860 / 1510, 0.328
        x, z = (960 - 545) / ppm / 1000, rr + (770 - 540) / ppm / 1000
        far = 14.0
        cam.sensor_width = 36
        cam.lens = 36 * far / (1920 / ppm / 1000)
        k = -1 if view == "side" else 1
        ob.location = (x, k * far, z)
        ob.rotation_euler = (math.radians(90), 0, 0 if k < 0 else math.radians(180))
    elif view[0] == "t" and view[1:].isdigit():
        f, d, h, phi, cu, cv, x0, yaw0 = json.loads((ROOT / "tools" / "turntable.json").read_text())["cam"]
        t = math.radians((int(view[1:]) - 1) * 10) + yaw0
        forward = Vector((math.sin(t) * math.cos(phi), math.cos(t) * math.cos(phi), -math.sin(phi)))
        at = Vector((x0 / 1000, 0, h / 1000)) - Vector((math.sin(t), math.cos(t), 0)) * d / 1000
        width, height = 1600, 1002
        ob.location = at
        ob.rotation_euler = forward.to_track_quat("-Z", "Y").to_euler()
        cam.sensor_width = 36
        cam.lens = 36 * f / 800
        cam.shift_x = (400 - cu) / 800
        cam.shift_y = (cv - 250.5) / 800
    else:
        angles = {"front": (90, 5, 1600, 1600), "rear": (-90, 7, 1600, 1600), "three": (38, 9, 1920, 1280), "back": (-42, 13, 1920, 1280),
                  "engine": (8, 6, 1920, 1280), "nose": (52, 12, 1920, 1280), "tank": (22, 20, 1920, 1280)}
        yaw, pitch, width, height = angles[view]
        yaw, pitch = math.radians(yaw), math.radians(pitch)
        target = Vector((0.72, 0, 0.66))
        span = {"front": 1.62, "rear": 1.62, "three": 2.45, "back": 2.45, "engine": 0.95, "nose": 1.1, "tank": 0.95}[view]
        if view == "engine":
            target = Vector((0.66, 0, 0.45))
        if view == "nose":
            target = Vector((1.22, 0, 0.92))
        if view == "tank":
            target = Vector((0.98, 0, 0.93))
        far = 9.0
        cam.sensor_width = 36
        cam.lens = 36 * far / span
        # yaw from the right hand side towards the front
        direction = Vector((math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch)))
        aim(target + direction * far, target)
    scene.render.resolution_x, scene.render.resolution_y = int(width * SCALE), int(height * SCALE)
    return ob


bpy.ops.wm.read_factory_settings(use_empty=True)
build_bike()
build_studio()
OUT.mkdir(parents=True, exist_ok=True)
for view in VIEWS:
    camera_for(view)
    bpy.context.scene.render.filepath = str(OUT / f"{view}.png")
    bpy.ops.render.render(write_still=True)
    print("rendered", view)
