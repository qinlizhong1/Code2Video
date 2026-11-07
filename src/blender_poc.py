"""Blender 教学骨架 PoC — 对齐 Manim TeachingScene 的最小等价物。

验证目标:
1. headless EEVEE 渲染(macOS Metal)是否可行,Workbench 兜底
2. 左侧讲义栏(中文文本) + 右侧网格动画区 的布局模型
3. 关键帧动画 + 480p15 MP4 输出,与 postprocess 约定兼容

运行: blender -b -P blender_poc.py
产物: /tmp/blender_poc.mp4
"""

import bpy

OUT = "/tmp/blender_poc.mp4"
FPS = 15
DURATION_S = 10
FRAMES = FPS * DURATION_S

# 布局常量(世界坐标,y 向上,相机从 -Y 看向 +Y 的正交正面)
PANEL_X = -6.0      # 左侧讲义栏中心
GRID_ORIGIN = (-1.5, 0.0, -2.5)   # 右侧动画网格左下角
GRID_STEP = (2.5, 0.0, 2.0)       # 网格步进(列, -, 行)


def grid_pos(col, row):
    """类似 TeachingScene.place_at_grid('B2') 的坐标映射。"""
    x = GRID_ORIGIN[0] + col * GRID_STEP[0]
    z = GRID_ORIGIN[2] + row * GRID_STEP[1] * -1 + row * GRID_STEP[2]
    return (x, 0.0, GRID_ORIGIN[2] + row * GRID_STEP[2])


def load_cjk_font():
    for path in (
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
    ):
        try:
            return bpy.data.fonts.load(path)
        except Exception:
            continue
    return None


def add_text(body, location, size=0.42, align_left=True, font=None):
    bpy.ops.object.text_add(location=location)
    ob = bpy.context.object
    ob.data.body = body
    ob.data.size = size
    ob.data.align_x = "LEFT" if align_left else "CENTER"
    ob.data.align_y = "CENTER"
    if font:
        ob.data.font = font
    # 文本默认朝 +Z(俯视),正面相机在 -Y:转 90° 面向镜头
    ob.rotation_euler = (1.5708, 0.0, 0.0)
    return ob


def setup_scene():
    scene = bpy.context.scene

    # 清场(默认 Cube/Light/Camera 重建)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()

    # 相机:正交正面
    cam = bpy.data.cameras.new("Cam")
    cam.type = "ORTHO"
    cam.ortho_scale = 15.5
    cam_ob = bpy.data.objects.new("Cam", cam)
    scene.collection.objects.link(cam_ob)
    cam_ob.location = (0.5, -14.0, 0.6)
    cam_ob.rotation_euler = (1.5708, 0.0, 0.0)  # 朝 +Y 看
    scene.camera = cam_ob

    # 灯光:太阳主光 + 补光(EEVEE 友好)
    sun = bpy.data.lights.new("Sun", "SUN")
    sun.energy = 3.0
    sun_ob = bpy.data.objects.new("Sun", sun)
    sun_ob.rotation_euler = (0.6, 0.2, 0.4)
    scene.collection.objects.link(sun_ob)

    fill = bpy.data.lights.new("Fill", "AREA")
    fill.energy = 200
    fill.size = 12
    fill_ob = bpy.data.objects.new("Fill", fill)
    fill_ob.location = (0.0, -8.0, 4.0)
    fill_ob.rotation_euler = (1.2, 0.0, 0.0)
    scene.collection.objects.link(fill_ob)

    # 左侧讲义栏(标题 + 要点,中文)
    font = load_cjk_font()
    add_text("Sec 1: 向量的直觉", (PANEL_X, 0.0, 4.2), size=0.5, font=font)
    lines = [
        "向量:有大小和方向",
        "箭头长度 = 大小",
        "箭头朝向 = 方向",
        "平移不改变向量",
    ]
    for i, line in enumerate(lines):
        add_text(line, (PANEL_X, 0.0, 3.0 - i * 0.9), size=0.38, font=font)

    # 参考底边线(正面视角下作为动画区下边界)
    bpy.ops.mesh.primitive_plane_add(size=1, location=(3.0, 0.0, -3.4))
    floor = bpy.context.object
    floor.scale = (6.0, 0.3, 0.02)
    floor.rotation_euler = (1.5708, 0.0, 0.0)
    return scene


def build_animation(scene):
    """讲义第 1 行对应动画:方块从 A1 移到 C3;第 2 行:球放大。"""
    # 动画 1:方块滑移 (帧 15 → 75,即 1s→5s)
    bpy.ops.mesh.primitive_cube_add(size=1.2, location=grid_pos(0, 0))
    cube = bpy.context.object
    cube.color = (0.95, 0.55, 0.2, 1.0)
    cube.active_material = make_mat("Orange", (0.95, 0.55, 0.2, 1.0))
    cube.keyframe_insert("location", frame=15)
    cube.location = grid_pos(2, 2)
    cube.keyframe_insert("location", frame=75)

    # 动画 2:球出现并放大 (帧 90 → 130)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.6, location=grid_pos(3, 1))
    sphere = bpy.context.object
    sphere.active_material = make_mat("Blue", (0.25, 0.5, 0.95, 1.0))
    sphere.scale = (0.01, 0.01, 0.01)
    sphere.keyframe_insert("scale", frame=90)
    sphere.scale = (1.0, 1.0, 1.0)
    sphere.keyframe_insert("scale", frame=130)

    scene.frame_start = 1
    scene.frame_end = FRAMES


def make_mat(name, rgba):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
    return mat


def setup_render(scene):
    r = scene.render
    r.resolution_x = 854
    r.resolution_y = 480
    r.fps = FPS
    # Blender 5.0+: 必须先声明媒体类型为 VIDEO,file_format 才接受 FFMPEG
    try:
        r.image_settings.media_type = "VIDEO"
    except AttributeError:
        pass  # 4.x 无此属性
    r.image_settings.file_format = "FFMPEG"
    r.ffmpeg.format = "MPEG4"
    r.ffmpeg.codec = "H264"
    r.filepath = OUT

    for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "BLENDER_WORKBENCH"):
        try:
            scene.render.engine = engine
            return engine
        except TypeError:
            continue
    return scene.render.engine


def main():
    scene = bpy.context.scene
    setup_scene()
    build_animation(scene)
    engine = setup_render(scene)
    print(f"[poc] engine = {engine}, frames = {FRAMES}, out = {OUT}")

    for ob in scene.objects:
        extra = ""
        if ob.type == "FONT":
            extra = f" body={ob.data.body[:12]!r} font={ob.data.font.name if ob.data.font else None}"
        print(f"[poc] obj {ob.type:8s} {ob.name}{extra} loc={tuple(round(v,2) for v in ob.location)}")

    try:
        bpy.ops.render.render(animation=True)
        print("[poc] RENDER OK")
    except Exception as e:
        if "WORKBENCH" not in engine:
            print(f"[poc] EEVEE 失败({e}),回退 Workbench")
            scene.render.engine = "BLENDER_WORKBENCH"
            bpy.ops.render.render(animation=True)
            print("[poc] RENDER OK (workbench fallback)")
        else:
            raise

    # 定点帧调试
    scene.render.image_settings.file_format = "PNG"
    for f in (15, 45, 75, 120):
        scene.frame_set(f)
        scene.render.filepath = f"/tmp/bpoc_f{f}.png"
        bpy.ops.render.render(write_still=True)
    print("[poc] debug stills done")


main()
