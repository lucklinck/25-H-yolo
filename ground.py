import socket
import json
import threading
import sqlite3
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import numpy as np
from collections import deque
import time

class WildlifeStation:
    def __init__(self):
        # 创建数据库
        self.conn = sqlite3.connect('wildlife_data.db')
        self.cursor = self.conn.cursor()
        self.create_database()
        
        # 初始化动物统计数据和网格数据
        self.animal_counts = {}
        self.grid_data = {}  # 存储每个网格的动物信息
        self.flight_path = deque(maxlen=100)  # 存储无人机飞行路径
        self.current_position = None  # 当前无人机位置
        
        # 设置UDP服务器
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.server_socket.bind(('192.168.183.6', 9999))
            print(f"成功绑定到 192.168.137.159:9999")
        except OSError as e:
            print(f"绑定失败: {e}")
            # 尝试绑定到回环地址
            try:
                self.server_socket.bind(('127.0.0.1', 9999))
                print(f"成功绑定到 127.0.0.1:9999")
            except OSError as e2:
                print(f"绑定失败: {e2}")
                messagebox.showerror("绑定错误", f"无法绑定到端口 9999\n{e}\n{e2}")
                self.root.destroy()
                return
        
        # 创建GUI
        self.root = tk.Tk()
        self.root.title("野生动物监测地面站")
        self.root.geometry("1200x500")  # 增大窗口尺寸以适应更大的网格
        
        self.setup_gui()
        
        # 启动数据接收线程
        self.receive_thread = threading.Thread(target=self.receive_data, daemon=True)
        self.receive_thread.start()
        
        # 启动路径更新线程
        self.path_update_thread = threading.Thread(target=self.update_path_display, daemon=True)
        self.path_update_thread.start()
        
        # 启动GUI主循环
        self.root.mainloop()

    def create_database(self):
        """创建数据库表"""
        # 观测数据表
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                grid_code TEXT NOT NULL,
                animal TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # 飞行路径表
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS flight_path (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                grid_code TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        self.conn.commit()

    def setup_gui(self):
        """设置GUI界面"""
        # 主框架
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # 左侧地图区域
        map_frame = ttk.LabelFrame(main_frame, text="监测区域地图 (9x7网格)")
        map_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 创建9x7网格地图
        self.create_grid_map(map_frame)
        
        # 右侧信息区域
        info_frame = ttk.Frame(main_frame)
        info_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 实时数据显示区域
        real_time_frame = ttk.LabelFrame(info_frame, text="实时监测数据")
        real_time_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.real_time_text = tk.Text(real_time_frame, height=8)
        self.real_time_text.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self.real_time_text.config(state=tk.DISABLED)
        
        # 飞行路径区域
        path_frame = ttk.LabelFrame(info_frame, text="无人机飞行路径")
        path_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.path_text = tk.Text(path_frame, height=5)
        self.path_text.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self.path_text.config(state=tk.DISABLED)
        self.path_text.tag_config("current", background="yellow")
        
        # 统计结果显示区域
        stats_frame = ttk.LabelFrame(info_frame, text="动物数量统计")
        stats_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.stats_text = tk.Text(stats_frame, height=6)
        self.stats_text.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self.stats_text.config(state=tk.DISABLED)
        
        # 按钮区域
        btn_frame = ttk.Frame(info_frame)
        btn_frame.pack(fill=tk.X, padx=5, pady=10)
        
        ttk.Button(btn_frame, text="历史查询", command=self.show_history).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="生成报告", command=self.generate_report).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="热力图", command=self.show_heatmap).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="飞行轨迹", command=self.show_flight_path).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="清除数据", command=self.clear_data).pack(side=tk.LEFT, padx=5)

        self.stats_text.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self.stats_text.config(state=tk.DISABLED)
        self.update_stats_display()  # 初始化显示

    def create_grid_map(self, parent):
        """创建9x7网格地图"""
        # 网格框架
        grid_frame = ttk.Frame(parent)
        grid_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # 创建行和列的标签
        columns = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I']  # 9列
        rows = ['1', '2', '3', '4', '5', '6', '7']  # 7行
        
        # 创建列标签
        for col_idx, col in enumerate(columns):
            label = ttk.Label(grid_frame, text=col, width=3, anchor="center")
            label.grid(row=0, column=col_idx+1, padx=1, pady=1)
        
        # 创建行标签
        for row_idx, row in enumerate(rows):
            label = ttk.Label(grid_frame, text=row, width=2, anchor="center")
            label.grid(row=row_idx+1, column=0, padx=1, pady=1)
        
        # 创建网格按钮
        self.grid_buttons = {}
        self.grid_centers = {}  # 存储每个网格的中心坐标
        for row_idx in range(7):  # 7行
            for col_idx in range(9):  # 9列
                grid_code = f"{columns[col_idx]}{rows[row_idx]}"
                
                # 创建按钮框架（用于放置按钮和位置指示器）
                btn_frame = tk.Frame(grid_frame, width=60, height=50)  # 减小按钮尺寸以适应更多网格
                btn_frame.grid(row=row_idx+1, column=col_idx+1, padx=1, pady=1, sticky="nsew")
                btn_frame.grid_propagate(False)  # 固定框架大小
                
                # 创建实际按钮
                btn = tk.Button(
                    btn_frame, 
                    text=grid_code,
                    width=4,  # 减小宽度
                    height=2,  # 减小高度
                    bg="lightgray",
                    command=lambda code=grid_code: self.show_grid_details(code))
                btn.place(relx=0.5, rely=0.5, anchor="center")
                self.grid_buttons[grid_code] = btn
                
                # 存储网格中心坐标（相对位置）
                self.grid_centers[grid_code] = (col_idx, row_idx)
                
                # 创建无人机位置指示器（初始隐藏）
                position_indicator = tk.Label(btn_frame, text="✈", font=("Arial", 10), bg="red", fg="white")  # 减小字体
                position_indicator.place(relx=0.8, rely=0.2, anchor="center")
                position_indicator.place_forget()  # 初始隐藏
                
                # 初始化网格数据
                self.grid_data[grid_code] = {}
        
        # 设置网格均匀分布
        for i in range(10):  # 0-9列
            grid_frame.columnconfigure(i, weight=1)
        for i in range(8):  # 0-7行
            grid_frame.rowconfigure(i, weight=1)

    def update_drone_position(self, grid_code):
        """更新无人机位置显示"""
        # 隐藏所有位置指示器
        for btn_frame in self.grid_buttons[grid_code].master.master.winfo_children():
            for widget in btn_frame.winfo_children():
                if isinstance(widget, tk.Label) and widget.cget("text") == "✈":
                    widget.place_forget()
        
        # 显示当前位置指示器
        if grid_code in self.grid_buttons:
            btn_frame = self.grid_buttons[grid_code].master
            for widget in btn_frame.winfo_children():
                if isinstance(widget, tk.Label) and widget.cget("text") == "✈":
                    widget.place(relx=0.8, rely=0.2, anchor="center")
                    break

    def update_grid_display(self, grid_code):
        """更新网格显示"""
        btn = self.grid_buttons[grid_code]
        animals = self.grid_data[grid_code]
        
        if not animals:
            btn.config(text=grid_code, bg="lightgray", fg="black")
            return
        
        # 获取主要动物和总数量
        main_animal = max(animals, key=animals.get)
        total = sum(animals.values())
        
        # 设置按钮文本和颜色
        btn.config(
            text=f"{grid_code}\n{main_animal}:{animals[main_animal]}",
            bg=self.get_animal_color(main_animal),
            fg="white"
        )
        
        # 添加悬停提示
        tooltip = "\n".join([f"{animal}: {count}" for animal, count in animals.items()])
        btn.config(tooltip_text=tooltip)
        
        # 绑定鼠标悬停事件显示详细提示
        btn.bind("<Enter>", lambda e, b=btn: self.show_tooltip(b))
        btn.bind("<Leave>", lambda e: self.hide_tooltip())

    def get_animal_color(self, animal):
        """根据动物类型返回颜色"""
        color_map = {
            "大象": "#8B4513",    # 棕色
            "老虎": "#FF8C00",    # 橙色
            "猴子": "#A0522D",    # 土褐色
            "狼": "#708090",      # 石板灰
            "孔雀": "#4B0082",    # 靛蓝色
        }
        return color_map.get(animal, "#6495ED")  # 默认蓝色

    def show_tooltip(self, button):
        """显示网格详细信息提示"""
        if hasattr(button, 'tooltip_text'):
            self.tooltip = tk.Toplevel(self.root)
            self.tooltip.wm_overrideredirect(True)
            self.tooltip.wm_geometry(f"+{button.winfo_rootx()}+{button.winfo_rooty() + button.winfo_height()}")
            
            label = tk.Label(
                self.tooltip, 
                text=button.tooltip_text,
                justify=tk.LEFT,
                background="#ffffe0",
                relief=tk.SOLID,
                borderwidth=1,
                padx=5,
                pady=5
            )
            label.pack()
    
    def hide_tooltip(self):
        """隐藏提示"""
        if hasattr(self, 'tooltip') and self.tooltip:
            self.tooltip.destroy()

    def receive_data(self):
        """接收无人机数据（完整修正版）"""
        print("[GROUND] UDP服务器已启动，等待数据...")
        while True:
            try:
                # 接收原始数据
                data, addr = self.server_socket.recvfrom(1024)
                print(f"[GROUND] 原始数据: {data.decode('utf-8')}")  # 调试输出

                # 解析JSON
                message = json.loads(data.decode('utf-8'))
                print(f"[GROUND] 解析后数据: {message}")  # 调试输出

                # 检查是否为位置信息
                if message.get("type") == "position":
                    grid = message["grid"]
                    self.flight_path.append((grid, datetime.now()))
                    self.current_position = grid
                    # 线程安全更新UI
                    self.root.after(0, lambda: self.update_drone_position(grid))
                    continue

                # 校验必要字段
                required_fields = ["grid", "animal", "quantity"]
                if not all(field in message for field in required_fields):
                    print(f"[GROUND] 错误：缺失必要字段！需包含: {required_fields}")
                    continue

                grid = message["grid"]
                animal = message["animal"]
                quantity = message["quantity"]

                # 打印调试信息
                print(f"[GROUND] 正在处理: 网格={grid}, 动物={animal}, 数量={quantity}")

                # 线程安全更新数据库和UI
                self.root.after(0, lambda: self._process_received_data(grid, animal, quantity))

            except json.JSONDecodeError as e:
                print(f"[GROUND] JSON解析失败: {e}\n原始数据: {data}")
            except Exception as e:
                print(f"[GROUND] 接收错误: {e}")

    def _process_received_data(self, grid, animal, quantity):
        """处理接收到的数据（线程安全内部方法）"""
        try:
            # 更新数据库
            self.cursor.execute(
                "INSERT INTO observations (grid_code, animal, quantity) VALUES (?, ?, ?)",
                (grid, animal, quantity)
            )
            self.conn.commit()

            # 更新内存数据
            self.animal_counts[animal] = self.animal_counts.get(animal, 0) + quantity

            # 更新所有UI组件
            self.root.after(0, lambda: [
                self.update_real_time_display(grid, animal, quantity),
                self.update_grid_display(grid),
                self.update_stats_display()  # 新增这行
            ])

        except Exception as e:
            print(f"[GROUND] 数据处理错误: {e}")

    def save_to_database(self, grid, animal, quantity):
        """保存数据到数据库"""
        try:
            # 保存观测数据
            self.cursor.execute('''
                INSERT INTO observations (grid_code, animal, quantity)
                VALUES (?, ?, ?)
            ''', (grid, animal, quantity))
            
            # 保存位置信息
            self.cursor.execute('''
                INSERT INTO flight_path (grid_code)
                VALUES (?)
            ''', (grid,))
            
            self.conn.commit()
            print(f"保存数据: {grid} - {animal} x {quantity}")
        except Exception as e:
            print(f"数据库错误: {e}")

    def update_path_display(self):
        """更新飞行路径显示"""
        while True:
            if self.flight_path:
                self.path_text.config(state=tk.NORMAL)
                self.path_text.delete(1.0, tk.END)
                
                # 显示最近的10个位置
                start_idx = max(0, len(self.flight_path) - 10)
                for i in range(start_idx, len(self.flight_path)):
                    grid, timestamp = self.flight_path[i]
                    
                    # 如果是当前位置，高亮显示
                    if i == len(self.flight_path) - 1:
                        self.path_text.insert(tk.END, 
                                            f"[{timestamp.strftime('%H:%M:%S')}] {grid} ✈\n", 
                                            "current")
                    else:
                        self.path_text.insert(tk.END, 
                                            f"[{timestamp.strftime('%H:%M:%S')}] {grid}\n")
                
                self.path_text.yview(tk.END)
                self.path_text.config(state=tk.DISABLED)
            
            time.sleep(0.5)  # 每0.5秒更新一次

    def update_real_time_display(self, grid, animal, quantity):
        """更新实时显示区域和统计面板"""
        # 更新实时日志
        self.real_time_text.config(state=tk.NORMAL)
        self.real_time_text.insert(tk.END,
                                   f"[{datetime.now().strftime('%H:%M:%S')}] "
                                   f"方格: {grid} | 动物: {animal} | 数量: {quantity}\n")
        self.real_time_text.yview(tk.END)
        self.real_time_text.config(state=tk.DISABLED)

        # 更新统计面板
        self.update_stats_display()  # 添加这行

    def update_stats_display(self):
        """专门更新统计面板"""
        self.stats_text.config(state=tk.NORMAL)
        self.stats_text.delete(1.0, tk.END)

        if not self.animal_counts:
            self.stats_text.insert(tk.END, "暂无统计数据\n")
        else:
            self.stats_text.insert(tk.END, "实时动物统计:\n\n")
            for animal, count in self.animal_counts.items():
                self.stats_text.insert(tk.END, f"{animal}: {count}只\n")

        self.stats_text.yview(tk.END)
        self.stats_text.config(state=tk.DISABLED)

    def show_grid_details(self, grid_code):
        """显示网格详细信息"""
        detail_window = tk.Toplevel(self.root)
        detail_window.title(f"网格 {grid_code} 详细数据")
        detail_window.geometry("400x300")
        
        # 创建文本区域
        text_area = tk.Text(detail_window, wrap=tk.WORD)
        text_area.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # 查询数据库获取该网格的所有记录
        try:
            self.cursor.execute("SELECT animal, quantity, timestamp FROM observations WHERE grid_code = ? ORDER BY timestamp DESC", (grid_code,))
            records = self.cursor.fetchall()
            
            if not records:
                text_area.insert(tk.END, f"网格 {grid_code} 未发现野生动物\n")
                return
            
            text_area.insert(tk.END, f"网格 {grid_code} 野生动物观测记录:\n\n")
            
            # 按动物种类汇总
            animal_summary = {}
            for animal, quantity, timestamp in records:
                text_area.insert(tk.END, f"- [{timestamp}] {animal}: {quantity}只\n")
                animal_summary[animal] = animal_summary.get(animal, 0) + quantity
            
            text_area.insert(tk.END, "\n汇总统计:\n")
            for animal, total in animal_summary.items():
                text_area.insert(tk.END, f"- {animal}: {total}只\n")
            
            text_area.config(state=tk.DISABLED)
        
        except Exception as e:
            text_area.insert(tk.END, f"查询失败: {e}")
            text_area.config(state=tk.DISABLED)

    def show_history(self):
        """显示历史数据查询窗口"""
        history_window = tk.Toplevel(self.root)
        history_window.title("历史观测数据")
        history_window.geometry("900x500")
        
        # 创建标签页
        tab_control = ttk.Notebook(history_window)
        
        # 观测数据标签页
        obs_frame = ttk.Frame(tab_control)
        tab_control.add(obs_frame, text='观测数据')
        
        # 飞行路径标签页
        path_frame = ttk.Frame(tab_control)
        tab_control.add(path_frame, text='飞行路径')
        
        tab_control.pack(expand=1, fill="both")
        
        # 观测数据表格
        obs_tree = ttk.Treeview(obs_frame, columns=("ID", "Grid", "Animal", "Quantity", "Time"), show="headings")
        obs_tree.heading("ID", text="ID")
        obs_tree.heading("Grid", text="方格代码")
        obs_tree.heading("Animal", text="动物名称")
        obs_tree.heading("Quantity", text="数量")
        obs_tree.heading("Time", text="时间")
        
        obs_tree.column("ID", width=50, anchor="center")
        obs_tree.column("Grid", width=100, anchor="center")
        obs_tree.column("Animal", width=150, anchor="center")
        obs_tree.column("Quantity", width=80, anchor="center")
        obs_tree.column("Time", width=200, anchor="center")
        
        obs_tree.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # 飞行路径表格
        path_tree = ttk.Treeview(path_frame, columns=("ID", "Grid", "Time"), show="headings")
        path_tree.heading("ID", text="ID")
        path_tree.heading("Grid", text="方格代码")
        path_tree.heading("Time", text="时间")
        
        path_tree.column("ID", width=50, anchor="center")
        path_tree.column("Grid", width=100, anchor="center")
        path_tree.column("Time", width=200, anchor="center")
        
        path_tree.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # 添加滚动条
        obs_scrollbar = ttk.Scrollbar(obs_frame, orient="vertical", command=obs_tree.yview)
        obs_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        obs_tree.configure(yscrollcommand=obs_scrollbar.set)
        
        path_scrollbar = ttk.Scrollbar(path_frame, orient="vertical", command=path_tree.yview)
        path_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        path_tree.configure(yscrollcommand=path_scrollbar.set)
        
        # 加载数据
        try:
            # 加载观测数据
            self.cursor.execute("SELECT * FROM observations ORDER BY timestamp DESC")
            obs_rows = self.cursor.fetchall()
            for row in obs_rows:
                obs_tree.insert("", tk.END, values=row)
            
            # 加载飞行路径数据
            self.cursor.execute("SELECT * FROM flight_path ORDER BY timestamp DESC")
            path_rows = self.cursor.fetchall()
            for row in path_rows:
                path_tree.insert("", tk.END, values=row)
        
        except Exception as e:
            messagebox.showerror("数据库错误", f"查询失败: {e}")

    def generate_report(self):
        """生成统计报告"""
        report_window = tk.Toplevel(self.root)
        report_window.title("动物数量统计报告")
        report_window.geometry("600x400")
        
        text_area = tk.Text(report_window, wrap=tk.WORD)
        text_area.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        try:
            # 获取动物总数
            self.cursor.execute("SELECT animal, SUM(quantity) FROM observations GROUP BY animal")
            animal_stats = self.cursor.fetchall()
            
            # 获取最早和最晚观测时间
            self.cursor.execute("SELECT MIN(timestamp), MAX(timestamp) FROM observations")
            time_range = self.cursor.fetchone()
            
            # 获取飞行路径总点数
            self.cursor.execute("SELECT COUNT(*) FROM flight_path")
            path_points = self.cursor.fetchone()[0]
            
            text_area.insert(tk.END, f"野生动物监测报告\n\n")
            text_area.insert(tk.END, f"观测时间范围: {time_range[0]} 至 {time_range[1]}\n")
            text_area.insert(tk.END, f"无人机飞行路径点数: {path_points}\n\n")
            text_area.insert(tk.END, "发现动物统计:\n")
            
            if not animal_stats:
                text_area.insert(tk.END, "未发现野生动物\n")
            else:
                for animal, count in animal_stats:
                    text_area.insert(tk.END, f"- {animal}: {count}只\n")
                
                text_area.insert(tk.END, f"\n总计: {sum(count for _, count in animal_stats)}只野生动物\n")
        
        except Exception as e:
            text_area.insert(tk.END, f"生成报告时出错: {e}")

    def show_heatmap(self):
        """显示动物分布热力图"""
        heatmap_window = tk.Toplevel(self.root)
        heatmap_window.title("动物分布热力图")
        heatmap_window.geometry("900x700")  # 增大窗口以适应更大的网格
        
        # 创建图形
        fig, ax = plt.subplots(figsize=(9, 7))
        
        # 准备热力图数据
        columns = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I']  # 9列
        rows = ['1', '2', '3', '4', '5', '6', '7']  # 7行
        
        # 创建7x9网格数据
        data = np.zeros((7, 9))  # 7行9列
        
        # 填充数据
        for i, row in enumerate(rows):
            for j, col in enumerate(columns):
                grid_code = f"{col}{row}"
                total = sum(self.grid_data[grid_code].values()) if self.grid_data[grid_code] else 0
                data[i, j] = total
        
        # 创建热力图
        im = ax.imshow(data, cmap="YlOrRd", interpolation='nearest')
        
        # 设置刻度
        ax.set_xticks(np.arange(len(columns)))
        ax.set_yticks(np.arange(len(rows)))
        ax.set_xticklabels(columns)
        ax.set_yticklabels(rows)
        
        # 添加网格数值
        for i in range(len(rows)):
            for j in range(len(columns)):
                ax.text(j, i, f"{data[i, j]:.0f}",
                        ha="center", va="center", color="black")
        
        # 添加标题和标签
        plt.title("野生动物分布热力图 (9x7网格)")
        plt.xlabel("列")
        plt.ylabel("行")
        plt.colorbar(im, ax=ax, label="动物数量")
        
        # 嵌入到Tkinter窗口
        canvas = FigureCanvasTkAgg(fig, master=heatmap_window)
        canvas.draw()
        canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

    def show_flight_path(self):
        """显示无人机飞行轨迹图"""
        path_window = tk.Toplevel(self.root)
        path_window.title("无人机飞行轨迹")
        path_window.geometry("900x700")  # 增大窗口以适应更大的网格
        
        # 创建图形
        fig, ax = plt.subplots(figsize=(9, 7))
        
        # 准备网格数据
        columns = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I']  # 9列
        rows = ['1', '2', '3', '4', '5', '6', '7']  # 7行
        
        # 创建坐标映射
        x_mapping = {col: i for i, col in enumerate(columns)}
        y_mapping = {row: i for i, row in enumerate(rows)}
        
        # 获取飞行路径数据
        self.cursor.execute("SELECT grid_code, timestamp FROM flight_path ORDER BY timestamp")
        path_data = self.cursor.fetchall()
        
        if not path_data:
            ax.text(0.5, 0.5, "无飞行路径数据", 
                   ha="center", va="center", fontsize=16)
            ax.set_title("无人机飞行轨迹")
        else:
            # 提取坐标
            x = []
            y = []
            times = []
            
            for grid, timestamp in path_data:
                col = grid[0]
                row = grid[1]
                x.append(x_mapping[col])
                y.append(y_mapping[row])
                times.append(timestamp)
            
            # 绘制轨迹
            ax.plot(x, y, 'b-', alpha=0.5)  # 轨迹线
            ax.plot(x, y, 'ro', markersize=4)  # 轨迹点
            
            # 标记起点和终点
            ax.plot(x[0], y[0], 'go', markersize=8, label='起点')  # 起点
            ax.plot(x[-1], y[-1], 'yo', markersize=8, label='终点')  # 终点
            
            # 添加方向箭头
            for i in range(0, len(x)-1, 3):
                dx = x[i+1] - x[i]
                dy = y[i+1] - y[i]
                ax.arrow(x[i], y[i], dx*0.7, dy*0.7, 
                         head_width=0.3, head_length=0.3, 
                         fc='blue', ec='blue')
            
            # 设置刻度和标签
            ax.set_xticks(np.arange(len(columns)))
            ax.set_yticks(np.arange(len(rows)))
            ax.set_xticklabels(columns)
            ax.set_yticklabels(rows)
            
            # 添加网格
            ax.grid(True, linestyle='--', alpha=0.7)
            
            # 添加标题和图例
            ax.set_title(f"无人机飞行轨迹 ({times[0]} 至 {times[-1]})")
            ax.legend()
            
            # 添加坐标点标签
            for i, (xi, yi) in enumerate(zip(x, y)):
                if i == 0 or i == len(x)-1 or i % 5 == 0:
                    ax.text(xi+0.1, yi+0.1, f"{columns[xi]}{rows[yi]}", fontsize=9)
        
        # 设置坐标轴范围
        ax.set_xlim(-0.5, len(columns)-0.5)
        ax.set_ylim(-0.5, len(rows)-0.5)
        
        # 嵌入到Tkinter窗口
        canvas = FigureCanvasTkAgg(fig, master=path_window)
        canvas.draw()
        canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

    def clear_data(self):
        """清除当前显示的实时数据"""
        self.real_time_text.config(state=tk.NORMAL)
        self.real_time_text.delete(1.0, tk.END)
        self.real_time_text.config(state=tk.DISABLED)
        
        self.stats_text.config(state=tk.NORMAL)
        self.stats_text.delete(1.0, tk.END)
        self.stats_text.config(state=tk.DISABLED)
        
        self.path_text.config(state=tk.NORMAL)
        self.path_text.delete(1.0, tk.END)
        self.path_text.config(state=tk.DISABLED)
        
        self.animal_counts = {}
        self.flight_path.clear()
        
        # 重置网格显示
        for grid_code in self.grid_buttons:
            btn = self.grid_buttons[grid_code]
            btn.config(text=grid_code, bg="lightgray", fg="black")
            self.grid_data[grid_code] = {}
        
        # 隐藏所有位置指示器
        for grid_code in self.grid_buttons:
            btn_frame = self.grid_buttons[grid_code].master
            for widget in btn_frame.winfo_children():
                if isinstance(widget, tk.Label) and widget.cget("text") == "✈":
                    widget.place_forget()

    def __del__(self):
        """清理资源"""
        if hasattr(self, 'server_socket'):
            self.server_socket.close()
        if hasattr(self, 'conn'):
            self.conn.close()

if __name__ == "__main__":
    WildlifeStation()