from ultralytics import YOLO
import torch
import os


def main():
    # 配置设置
    DATA_YAML = "animals.yaml"  # 替换为你的数据集配置文件
    PRETRAINED_MODEL = "yolov8s.pt"
    OUTPUT_DIR = "runs/detect/train"
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # 训练参数
    args = {
        "data": DATA_YAML,
        "model": PRETRAINED_MODEL,
        "epochs": 100,
        "imgsz": 640,
        "batch": 8,
        "workers": 0,  # Windows下建议设为0避免多进程问题
        "optimizer": "auto",
        "lr0": 0.01,
        "lrf": 0.01,
        "weight_decay": 0.0005,

        # 数据增强
        "hsv_h": 0.015,
        "hsv_s": 0.7,
        "hsv_v": 0.4,
        "fliplr": 0.5,
        "mosaic": 1.0,
        "mixup": 0.1,

        # 损失权重
        "cls": 1.0,
        "box": 1.0,
        "dfl": 1.0,

        "patience": 30,
        "device": "0" if torch.cuda.is_available() else "cpu",
    }

    # 训练模型
    model = YOLO(args["model"])
    results = model.train(**args)

    # 验证模型
    val_results = model.val()
    print(f"mAP@0.5: {val_results.box.map}")


if __name__ == '__main__':
    main()  # 确保主函数在if __name__ == '__main__'中执行