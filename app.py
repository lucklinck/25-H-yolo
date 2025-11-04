import cv2
import numpy as np
from ultralytics import YOLO
import socket
import json
from datetime import datetime
from collections import defaultdict
import time

# Configuration
MODEL_PATH = 'runs/detect/train3/weights/best.pt'
VIDEO_SOURCE = 0  # Camera
GROUND_IP = '127.0.0.1'  # 本地测试用
GROUND_PORT = 9999

# Load model
model = YOLO(MODEL_PATH)
class_names = ['elephant', 'monkey', 'peacock', 'tiger', 'wolf']

# Tracking variables
counted_objects = set()
track_history = {}
total_appearances = defaultdict(int)
frame_count = 0

# Initialize video capture
cap = cv2.VideoCapture(VIDEO_SOURCE, cv2.CAP_DSHOW)  # 使用DSHOW避免警告
assert cap.isOpened(), "Camera Error"

# Initialize UDP socket
udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
udp_socket.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1)  # 禁用缓冲
print(f"[APP2] UDP发送目标: {GROUND_IP}:{GROUND_PORT}")

# Counter display position
count_x, count_y = 20, 50

while True:
    ret, frame = cap.read()
    if not ret:
        print("警告: 读取帧失败")
        break

    frame_count += 1
    current_frame_objects = set()

    # Run detection
    results = model.track(frame, persist=True, verbose=False, conf=0.6)

    if results and hasattr(results[0], 'boxes'):
        for box in results[0].boxes:
            if not box.id:
                continue

            obj_id = int(box.id)
            x1, y1, x2, y2 = map(int, box.xyxy[0])
            cls_id = int(box.cls)
            animal = class_names[cls_id]

            current_frame_objects.add(obj_id)
            track_history[obj_id] = (cls_id, frame_count)

            if obj_id not in counted_objects:
                counted_objects.add(obj_id)
                total_appearances[animal] += 1
                print(f"COUNTED: {animal} (ID:{obj_id}) | Total: {total_appearances[animal]}")

                # 发送数据到地面站
                message = {
                    "grid": "A1",  # 测试用固定网格
                    "animal": animal,
                    "quantity": 1,
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                }
                try:
                    udp_socket.sendto(json.dumps(message).encode('utf-8'), (GROUND_IP, GROUND_PORT))
                    print(f"[APP2] 已发送: {message}")
                except Exception as e:
                    print(f"[APP2] 发送失败: {e}")

            # Draw bounding box
            color = (0, 255, 0) if obj_id in counted_objects else (0, 0, 255)
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cv2.putText(frame, f"{animal} ID:{obj_id}", (x1, y1 - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)

    # Clean up old tracks
    for obj_id in list(track_history.keys()):
        if frame_count - track_history[obj_id][1] > 30:
            track_history.pop(obj_id)
            if obj_id in counted_objects:
                counted_objects.remove(obj_id)

    # Display counters
    y_offset = count_y
    cv2.putText(frame, "Unique Animals:", (count_x, y_offset),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 0, 0), 2)
    y_offset += 30

    unique_counts = {name: 0 for name in class_names}
    for obj_id in counted_objects:
        if obj_id in track_history:
            animal = class_names[track_history[obj_id][0]]
            unique_counts[animal] += 1

    for name in class_names:
        cv2.putText(frame, f"{name}: {unique_counts[name]}", (count_x, y_offset),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 0, 0), 2)
        y_offset += 30

    cv2.putText(frame, "Total Counted:", (count_x, y_offset),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
    y_offset += 30

    for name in class_names:
        cv2.putText(frame, f"{name}: {total_appearances[name]}", (count_x, y_offset),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        y_offset += 30

    cv2.imshow('Linked Counting System', frame)
    if cv2.waitKey(1) == 27:  # ESC退出
        break

# 释放资源
cap.release()
cv2.destroyAllWindows()
udp_socket.close()

# 打印最终统计
print("\nFinal Statistics:")
print("Unique Animals Count:")
for name in class_names:
    print(f"{name}: {unique_counts[name]}")
print("\nTotal Counted:")
for name in class_names:
    print(f"{name}: {total_appearances[name]}")