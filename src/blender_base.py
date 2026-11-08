"""Blender 教学骨架 — Code2Video blender 引擎运行时。

本文件源码会被整体注入生成的 section 脚本(等价于 Manim 的 base_class)。
生成代码只组合本骨架的原语,不裸写 bpy API。

Blender 5.x 已知坑(改动前先读):
  1. image_settings.media_type 必须先设为 "VIDEO",file_format 才接受 "FFMPEG"
  2. 引擎标识是 BLENDER_EEVEE(4.2 时代的 _NEXT 不存在)
  3. FONT 文本默认朝 +Z(俯视可读),正面相机在 -Y:必须 rotation_euler.x = pi/2
"""

import bpy
from mathutils import Vector

FPS = 15
RES_X, RES_Y = 854, 480
OUT_DEFAULT = "/tmp/blender_section.mp4"

# 纯净模式(默认):PANEL_ON=False 不渲染左侧讲义栏,动画网格居中全屏。
# agent 在用户关闭纯净模式时会翻转下一行布尔值(讲义栏+右置网格)。
PANEL_ON = False

if PANEL_ON:
    PANEL_X = -6.0
    GRID_ORIGIN = (-1.5, 0.0, -2.5)
    GRID_STEP = (2.5, 0.0, 2.0)
else:
    # 纯净网格:生成代码习惯锚定 grid(0,0) 并使用 col 0-4 / row 0-3,
    # 因此原点按「典型使用区间落在画面中部」定标(而非整张点阵几何居中)。
    GRID_ORIGIN = (-3.5, 0.0, -1.6)
    GRID_STEP = (2.5, 0.0, 1.7)

LINE_WHITE = (0.92, 0.92, 0.92, 1.0)
LINE_HIGHLIGHT = (0.98, 0.72, 0.15, 1.0)


def _load_cjk_font():
    for path in (
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
    ):
        try:
            return bpy.data.fonts.load(path)
        except Exception:
            continue
    return None


def _mat(name, rgba):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
    return mat


class SceneCtx:
    def __init__(self, title, lines):
        self.scene = bpy.context.scene
        self.font = _load_cjk_font()
        self.lines = []
        self.line_mats = []
        self._fit_pts = []  # 取景点(x,z):对象初始位 + 动画目标位,供纯净模式自适应取景
        self._camera_authored = False  # 显式镜头原语使用后 autofit 让位
        self._setup_camera_lights()
        self._setup_panel(title, lines)

    # -- 基础设施 -----------------------------------------------------

    def _setup_camera_lights(self):
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.object.delete()

        cam = bpy.data.cameras.new("Cam")
        cam.type = "ORTHO"
        cam.ortho_scale = 15.5
        cam_ob = bpy.data.objects.new("Cam", cam)
        self.scene.collection.objects.link(cam_ob)
        cam_ob.location = (0.5, -14.0, 0.6)
        cam_ob.rotation_euler = (1.5708, 0.0, 0.0)
        self.scene.camera = cam_ob
        self.cam = cam
        self.cam_ob = cam_ob

    def _track(self, *pts):
        """登记取景点:3 元组/Vector 取 (x, z)。"""
        for p in pts:
            if p is None:
                continue
            self._fit_pts.append((p[0], p[-1]))

    def _autofit_camera(self):
        """纯净模式:按内容包围盒居中取景(LLM 用格区间不可控,固定原点无法保证居中)。"""
        if PANEL_ON or self._camera_authored or not self._fit_pts:
            return
        xs = [p[0] for p in self._fit_pts]
        zs = [p[1] for p in self._fit_pts]
        span_x = max(max(xs) - min(xs), 4.0)
        span_z = max(max(zs) - min(zs), 2.6)
        self.cam_ob.location.x = (min(xs) + max(xs)) / 2
        self.cam_ob.location.z = (min(zs) + max(zs)) / 2
        # HORIZONTAL sensor fit:可视宽 = ortho_scale,可视高 = ortho_scale * RES_Y/RES_X
        self.cam.ortho_scale = max(span_x, span_z * RES_X / RES_Y) * 1.25

        sun = bpy.data.lights.new("Sun", "SUN")
        sun.energy = 3.0
        sun_ob = bpy.data.objects.new("Sun", sun)
        sun_ob.rotation_euler = (0.6, 0.2, 0.4)
        self.scene.collection.objects.link(sun_ob)

        fill = bpy.data.lights.new("Fill", "AREA")
        fill.energy = 200
        fill.size = 12
        fill_ob = bpy.data.objects.new("Fill", fill)
        fill_ob.location = (0.0, -8.0, 4.0)
        fill_ob.rotation_euler = (1.2, 0.0, 0.0)
        self.scene.collection.objects.link(fill_ob)

    def _setup_panel(self, title, lines):
        if not PANEL_ON:
            return  # 纯净模式:不渲染讲义栏;highlight_line 对空列表自动无操作
        self._text(title, (PANEL_X, 0.0, 4.2), size=0.5)
        for i, line in enumerate(lines):
            ob = self._text(line, (PANEL_X, 0.0, 3.0 - i * 0.9), size=0.38)
            mat = _mat(f"Line{i}", LINE_WHITE)
            ob.data.materials.append(mat)
            self.lines.append(ob)
            self.line_mats.append(mat)

    def _text(self, body, loc, size):
        bpy.ops.object.text_add(location=loc)
        ob = bpy.context.object
        ob.data.body = body
        ob.data.size = size
        ob.data.align_x = "LEFT"
        ob.data.align_y = "CENTER"
        if self.font:
            ob.data.font = self.font
        ob.rotation_euler = (1.5708, 0.0, 0.0)  # 坑③:朝向正面相机
        return ob

    # -- 语义原语 -----------------------------------------------------

    def grid(self, col, row):
        """右侧动画区网格坐标(类似 Manim place_at_grid)。"""
        x = GRID_ORIGIN[0] + col * GRID_STEP[0]
        z = GRID_ORIGIN[2] + row * GRID_STEP[2]
        return (x, 0.0, z)

    def axes_2d(self, size=4.5):
        """原点在 grid(0,0) 的平面坐标轴(x 横 / 竖直向上)。"""
        origin = self.grid(0, 0)
        self._track(origin, (origin[0] + size, 0.0, origin[2]), (origin[0], 0.0, origin[2] + size))
        self._bar(Vector(origin), Vector(origin) + Vector((size, 0, 0)), (0.6, 0.62, 0.68), 0.03)
        self._bar(Vector(origin), Vector(origin) + Vector((0, 0, size)), (0.6, 0.62, 0.68), 0.03)

    def _bar(self, p_from: Vector, p_to: Vector, color, radius):
        v = p_to - p_from
        bpy.ops.mesh.primitive_cylinder_add(radius=radius, depth=v.length)
        ob = bpy.context.object
        ob.rotation_euler = v.normalized().to_track_quat("Z", "Y").to_euler()
        ob.location = (p_from + p_to) / 2
        ob.active_material = _mat("Bar", (*color, 1.0))
        return ob

    def arrow(self, p_from, p_to, color=(0.25, 0.55, 0.95), radius=0.05):
        """带箭头的向量:圆柱箭杆 + 圆锥箭头。坐标为 3 元组 (x, y, z)。"""
        p_from, p_to = Vector(p_from), Vector(p_to)
        self._track(p_from, p_to)
        v = p_to - p_from
        d = v.normalized()
        tip_len = min(0.35, v.length * 0.4)
        shaft_len = max(v.length - tip_len, 0.05)

        bpy.ops.mesh.primitive_cylinder_add(radius=radius, depth=shaft_len)
        shaft = bpy.context.object
        shaft.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        shaft.location = p_from + d * (shaft_len / 2)
        shaft.active_material = _mat("Shaft", (*color, 1.0))

        bpy.ops.mesh.primitive_cone_add(radius1=radius * 3.2, radius2=0.0, depth=tip_len)
        tip = bpy.context.object
        tip.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        tip.location = p_from + d * (shaft_len + tip_len / 2)
        tip.active_material = _mat("Tip", (*color, 1.0))
        return shaft

    def sphere(self, pos, color=(0.4, 0.8, 0.4), radius=0.55):
        self._track(pos)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, location=pos)
        ob = bpy.context.object
        ob.active_material = _mat("Sph", (*color, 1.0))
        return ob

    def cube(self, pos, color=(0.95, 0.55, 0.2), size=1.1):
        self._track(pos)
        bpy.ops.mesh.primitive_cube_add(size=size, location=pos)
        ob = bpy.context.object
        ob.active_material = _mat("Cube", (*color, 1.0))
        return ob

    def label(self, text, pos, size=0.32):
        self._track(pos, (pos[0] + len(str(text)) * size * 0.62, pos[1] if len(pos) > 1 else 0.0, pos[-1]))
        return self._text(text, pos, size)

    def highlight_line(self, i, frame):
        """讲义第 i 行(0 起)在 frame 帧变为高亮色,其余行保持白色。"""
        for j, mat in enumerate(self.line_mats):
            bsdf = mat.node_tree.nodes.get("Principled BSDF")
            if not bsdf:
                continue
            bsdf.inputs["Base Color"].default_value = LINE_HIGHLIGHT if j == i else LINE_WHITE
            bsdf.inputs["Base Color"].keyframe_insert("default_value", frame=frame)

    # -- 关键帧助手 ---------------------------------------------------

    def animate_move(self, obj, to, f0, f1):
        self._track(to)
        obj.keyframe_insert("location", frame=f0)
        obj.location = to
        obj.keyframe_insert("location", frame=f1)

    def animate_scale(self, obj, f0, f1, s0=0.01, s1=1.0):
        obj.scale = (s0, s0, s0)
        obj.keyframe_insert("scale", frame=f0)
        obj.scale = (s1, s1, s1)
        obj.keyframe_insert("scale", frame=f1)

    def camera_move(self, to, f0, f1, zoom=None):
        """镜头移动(可选变焦)。to=(x,z);使用后禁用自适应取景(autofit)。"""
        self._camera_authored = True
        self.cam_ob.keyframe_insert("location", frame=f0)
        self.cam_ob.location.x, self.cam_ob.location.z = to[0], to[-1]
        self.cam_ob.keyframe_insert("location", frame=f1)
        if zoom is not None:
            self.cam.keyframe_insert("ortho_scale", frame=f0)
            self.cam.ortho_scale = zoom
            self.cam.keyframe_insert("ortho_scale", frame=f1)

    # -- 输出 ---------------------------------------------------------

    def finish(self, out=OUT_DEFAULT, frame_end=150):
        import os
        out_dir = os.path.dirname(str(out))
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        self._autofit_camera()
        scene = self.scene
        scene.frame_start = 1
        scene.frame_end = frame_end
        r = scene.render
        r.resolution_x = RES_X
        r.resolution_y = RES_Y
        r.fps = FPS
        try:
            r.image_settings.media_type = "VIDEO"  # 坑①
        except AttributeError:
            pass
        r.image_settings.file_format = "FFMPEG"
        r.ffmpeg.format = "MPEG4"
        r.ffmpeg.codec = "H264"
        r.filepath = out

        engine = "BLENDER_EEVEE"  # 坑②
        try:
            scene.render.engine = engine
            bpy.ops.render.render(animation=True)
            print(f"[blender-base] RENDER OK engine={engine} out={out}")
        except Exception as e:
            print(f"[blender-base] EEVEE 失败({e}),回退 Workbench")
            scene.render.engine = "BLENDER_WORKBENCH"
            bpy.ops.render.render(animation=True)
            print(f"[blender-base] RENDER OK engine=BLENDER_WORKBENCH out={out}")


def setup_teaching_scene(title, lines):
    """入口:清场、相机、灯光、左侧讲义栏。返回 SceneCtx。"""
    return SceneCtx(title, lines)
