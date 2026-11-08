base_class = """
class TeachingScene(Scene):
    # 纯净模式(默认):不渲染标题与左侧讲义栏,动画网格居中全屏。
    # agent 在用户关闭纯净模式时会翻转本行布尔值(讲义栏+右置网格)。
    CLEAN_MODE = True

    def setup_layout(self, title_text, lecture_lines):
        # BASE
        self.camera.background_color = "#000000"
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
"""
