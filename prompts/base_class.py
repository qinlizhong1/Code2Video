base_class = """
class TeachingScene(MovingCameraScene):
    # 纯净模式(默认):不渲染标题与左侧讲义栏,动画网格居中全屏。
    # agent 在用户关闭纯净模式时会翻转本行布尔值(讲义栏+右置网格)。
    CLEAN_MODE = True

    def setup_layout(self, title_text, lecture_lines):
        # BASE
        self.camera.background_color = "#000000"
        self._frame_w0 = self.camera.frame.width
        # 标题/讲义对象始终构建(兼容生成代码引用),纯净模式下不加入场景
        self.title = Text(title_text, font="PingFang SC", font_size=28, color=WHITE).to_edge(UP)
        lecture_texts = [Text(line, font="PingFang SC", font_size=22, color=WHITE) for line in lecture_lines]
        self.lecture = VGroup(*lecture_texts).arrange(DOWN, aligned_edge=LEFT).scale(0.8)
        self.lecture.to_edge(LEFT, buff=0.2)

        # Fine-grained animation grid (6x6)
        self.grid = {}
        rows = ["A", "B", "C", "D", "E", "F"]  # Top to bottom
        cols = ["1", "2", "3", "4", "5", "6"]  # Left to right

        if self.CLEAN_MODE:
            # 纯净模式:原点按典型使用区间(B-D 列/A-C 行)居中定标,动画落在画面中部
            origin_x, origin_y, step = -1.5, 2.0, 1.0
        else:
            # 讲义栏模式:渲染左侧文字,动画网格偏右
            self.add(self.title)
            self.add(self.lecture)
            origin_x, origin_y, step = 0.5, 2.2, 1.0

        for i, row in enumerate(rows):
            for j, col in enumerate(cols):
                x = origin_x + j * step
                y = origin_y - i * step
                self.grid[f"{row}{col}"] = np.array([x, y, 0])

    def place_at_grid(self, mobject, grid_pos, scale_factor=1.0):
        mobject.scale(scale_factor)
        mobject.move_to(self.grid[grid_pos])
        return mobject

    def place_in_area(self, mobject, top_left, bottom_right, scale_factor=1.0):
        tl_pos = self.grid[top_left]
        br_pos = self.grid[bottom_right]

        # Calculate center of the area
        center_x = (tl_pos[0] + br_pos[0]) / 2
        center_y = (tl_pos[1] + br_pos[1]) / 2
        center = np.array([center_x, center_y, 0])

        mobject.scale(scale_factor)
        mobject.move_to(center)
        return mobject

    # Camera primitives(镜头跟随讲解焦点;target 接受 mobject/网格串如 'C3'/np.array)
    def camera_focus(self, target, zoom=1.4, run_time=1.0):
        if isinstance(target, str):
            target = self.grid[target]
        self.play(self.camera.frame.animate.move_to(target).set(width=self._frame_w0 / zoom),
                  run_time=run_time)

    def camera_reset(self, run_time=1.0):
        self.play(self.camera.frame.animate.move_to(ORIGIN).set(width=self._frame_w0),
                  run_time=run_time)

    # ---- CS 语义组件(标准组件+自由组合;网格/对象定位后可用) ----
    def node_box(self, label, color="#4C8BF5", w=1.7, h=0.72):
        # 通用节点(Client/Server/Queue/CPU/Broker):带标签圆角盒
        box = RoundedRectangle(corner_radius=0.12, width=w, height=h, stroke_color=color,
                               fill_color=color, fill_opacity=0.25, stroke_width=2.5)
        text = Text(label, font="PingFang SC", font_size=22, color=WHITE).move_to(box)
        return VGroup(box, text)

    def packet(self, text, color="#F4A261"):
        # 数据包/消息芯片,配合 send_packet 沿箭头飞行
        w = max(0.9, 0.34 * len(str(text)) + 0.3)
        chip = RoundedRectangle(corner_radius=0.08, width=w, height=0.44, stroke_color=color,
                                fill_color=color, fill_opacity=0.9)
        return VGroup(chip, Text(str(text), font="PingFang SC", font_size=18, color="#1b1b1b").move_to(chip))

    def send_packet(self, pkt, src, dst, color="#9AA5B1", run_time=1.2):
        # 网络交互原语:画 src->dst 箭头并驱动数据包飞行(src/dst 接受节点/网格串/坐标)
        def _pos(t):
            if isinstance(t, str):
                return self.grid[t]
            if hasattr(t, "get_center"):
                return t.get_center()
            return np.array(t, dtype=float)
        s, d = _pos(src), _pos(dst)
        arrow = Arrow(s, d, buff=0.55, stroke_color=color, max_tip_length_to_length_ratio=0.18)
        self.play(FadeIn(arrow), run_time=0.4)
        self.play(FadeIn(pkt.move_to(s)), MoveAlongPath(pkt, Line(s, d)), run_time=run_time)
        return arrow

    def level_stack(self, labels, colors=None, width=3.0):
        # 层级结构(L1/L2/L3/DRAM、协议栈、内存金字塔):自上而下逐层加宽
        colors = colors or ["#4C8BF5", "#2A9D8F", "#E9C46A", "#E76F51"]
        rows = []
        for i, lab in enumerate(labels):
            c = colors[i % len(colors)]
            bar = Rectangle(width=width + 0.55 * i, height=0.52, stroke_color=c,
                            fill_color=c, fill_opacity=0.3)
            rows.append(VGroup(bar, Text(str(lab), font="PingFang SC", font_size=20, color=WHITE).move_to(bar)))
        return VGroup(*rows).arrange(DOWN, buff=0.14)

    def array_bars(self, values, labels=None, width=7.0, max_h=2.1, color="#4C8BF5"):
        # 数组柱(排序/查找/比较):高度按值比例、底部对齐;每根含值标签
        vmax = max(values) if values else 1
        n = max(len(values), 1)
        bw = width / n - 0.12
        bars = []
        for i, v in enumerate(values):
            h = max(0.28, max_h * v / (vmax or 1))
            bar = Rectangle(width=bw, height=h, stroke_color=color, fill_color=color, fill_opacity=0.45)
            cap = Text(str(labels[i] if labels else v), font="PingFang SC", font_size=16, color=WHITE)
            cap.next_to(bar, DOWN, buff=0.07)
            bars.append(VGroup(bar, cap))
        group = VGroup(*bars).arrange(RIGHT, buff=0.12)
        base_y = min(b[0].get_bottom()[1] for b in bars)
        for b in bars:
            b[0].align_to(np.array([0, base_y, 0]), DOWN)
            b[1].next_to(b[0], DOWN, buff=0.07)
        return group
"""
